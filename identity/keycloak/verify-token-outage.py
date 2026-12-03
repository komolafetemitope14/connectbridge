#!/usr/bin/env python3
"""Check actual machine token expiration during a controlled local Keycloak outage."""
import json
from pathlib import Path
import runpy
import secrets
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from provision import PRIVATE, ROOT, SERVICES
from replay import NoRedirect
from verify import ISSUER, fetch_json, pkce_token, post

api = runpy.run_path(str(Path(__file__).with_name("verify-applications.py")))
reliability = runpy.run_path(str(Path(__file__).with_name("verify-container-replay.py")))
kc = ["docker", "compose", "--env-file", "deployment/docker/.env.phase9",
      "--env-file", "deployment/docker/phase9-images.env", "-f", "deployment/docker/compose.phase9.yaml"]
ORIGIN = "http://127.0.0.1:8090"


def admin_service():
    env = dict(item.split("=", 1) for item in (ROOT / "deployment/docker/.env.phase9").read_text().splitlines())
    client = build_opener(NoRedirect())
    with client.open(post(ORIGIN + "/realms/master/protocol/openid-connect/token", {
        "grant_type": "password", "client_id": "admin-cli", "username": "local-bootstrap-admin",
        "password": env["PHASE9_ADMIN_PASSWORD"],
    }), timeout=10) as response:
        access = json.load(response)["access_token"]

    def request(path, data=None):
        target = ORIGIN + "/admin/realms/connectbridge/clients" + path
        method = "GET" if data is None else "PUT"
        body = None if data is None else json.dumps(data).encode()
        with client.open(Request(target, body, {"Authorization": "Bearer " + access,
                                               "Content-Type": "application/json"}, method=method),
                         timeout=10) as response:
            return json.load(response) if response.status == 200 else None
    return request


def main():
    status = api["status"]
    submit_url = api["ORDERS"] + "/api/v1/orders"
    body = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    identity = json.loads((PRIVATE / "test-identities.json").read_text())
    backups = {}
    admin = admin_service()
    try:
        for client_id in SERVICES:
            match, = admin("?" + urlencode({"clientId": client_id}))
            path = "/" + match["id"]
            original = admin(path)
            backups[path] = original
            admin(path, {**original, "attributes": {**original.get("attributes", {}), "access.token.lifespan": "35"}})
        discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
        for client_id in SERVICES:
            with build_opener(NoRedirect()).open(post(discovery["token_endpoint"], {
                "grant_type": "client_credentials", "client_id": client_id,
                "client_secret": identity["services"][client_id],
            }), timeout=10) as response:
                assert 30 <= json.load(response)["expires_in"] <= 35
        reliability["compose"]("restart", "middleware")
        reliability["wait_for"](lambda: api["request"](api["ORDERS"] + "/actuator/health/readiness")[0] == 200
                                if port_ready() else False)
        customer = pkce_token(discovery, "order-user", identity["users"]["order-user"])
        status(202, submit_url, customer, body, {"Idempotency-Key": secrets.token_hex(16)})
        warmed = time.monotonic()
        subprocess.run([*kc, "stop", "keycloak"], check=True)
        status(202, submit_url, customer, body, {"Idempotency-Key": secrets.token_hex(16)})
        time.sleep(max(0, 37 - (time.monotonic() - warmed)))
        for app in (api["CRM"], api["INVENTORY"], api["BILLING"], api["ORDERS"]):
            status(200, app + "/actuator/health/liveness")
        key = secrets.token_hex(16)
        start = time.monotonic()
        response, problem = api["request"](submit_url, customer, body, {"Idempotency-Key": key})
        assert response in (503, 504) and problem["errorCode"] in ("DEPENDENCY_UNAVAILABLE", "DEPENDENCY_TIMEOUT")
        assert time.monotonic() - start < 4
        assert reliability["sql"]("middleware", f"SELECT count(*) FROM idempotency_records WHERE idempotency_key='{key}'") == "0"
        status(401, submit_url, body=body, extra={"Idempotency-Key": key})
        print("PASS actual expired machine credentials fail within the dependency deadline while liveness remains independent")
    finally:
        subprocess.run([*kc, "up", "-d", "--wait", "keycloak"], check=True)
        if backups:
            restore = admin_service()
            for path, original in backups.items():
                attributes = original.get("attributes", {})
                # Keycloak merges client attributes on PUT. Restore the effective realm
                # default explicitly when the client previously inherited it.
                restore(path, {**original, "attributes": {
                    **attributes, "access.token.lifespan": attributes.get("access.token.lifespan") or "300",
                }})
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
    for client_id in SERVICES:
        with build_opener(NoRedirect()).open(post(discovery["token_endpoint"], {
            "grant_type": "client_credentials", "client_id": client_id,
            "client_secret": identity["services"][client_id],
        }), timeout=10) as response:
            assert json.load(response)["expires_in"] >= 295
    customer = pkce_token(discovery, "order-user", identity["users"]["order-user"])
    status(202, submit_url, customer, body, {"Idempotency-Key": key})
    print("PASS restored machine token lifetimes and recovered order acceptance with the same previously rejected key")


def port_ready():
    try:
        return api["request"](api["ORDERS"] + "/actuator/health/readiness")[0] == 200
    except OSError:
        return False


if __name__ == "__main__":
    main()
