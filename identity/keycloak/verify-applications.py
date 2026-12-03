#!/usr/bin/env python3
"""Check the isolated Phase 9B services with real Keycloak access tokens."""
import base64
import json
import secrets
import subprocess
import sys
import time
import traceback
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from replay import NoRedirect

from provision import BILLING_CLIENT, PRIVATE, SERVICES
from verify import ISSUER, fetch_json, pkce_token, token

CRM = "http://127.0.0.1:8081"
INVENTORY = "http://127.0.0.1:8082"
BILLING = "http://127.0.0.1:8083"
ORDERS = "http://127.0.0.1:8084"


def request(url, bearer=None, body=None, extra=None):
    headers = {"X-Correlation-ID": "phase9b-verification", **(extra or {})}
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    if body is not None:
        headers["Content-Type"] = "application/json"
    action = Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        response = build_opener(NoRedirect()).open(action, timeout=12)
    except HTTPError as failure:
        response = failure
    with response:
        return response.status, json.load(response)


def status(expected, url, bearer=None, body=None, extra=None):
    actual, payload = request(url, bearer, body, extra)
    if actual != expected:
        raise AssertionError(f"Expected HTTP {expected}, got {actual}")
    return payload


def main():
    data = json.loads((PRIVATE / "test-identities.json").read_text())
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")

    def human(name, client="cb-cli"):
        return pkce_token(discovery, name, data["users"][name], client)

    customer = human("order-user")
    inspector = human("inspector")
    replay = human("replay-operator")
    bill_reader = human("inspector", BILLING_CLIENT)
    machines = {name: token(discovery, {"grant_type": "client_credentials", "client_id": name,
                                       "client_secret": data["services"][name]}) for name in SERVICES}
    crm_url = CRM + "/api/v1/customers/CUST-001"
    stock_url = INVENTORY + "/api/v1/inventory/check"
    items = {"items": [{"productId": "PROD-001", "quantity": 2}]}
    status(401, crm_url)
    status(401, crm_url, customer)
    status(200, crm_url, machines["middleware-crm"])
    status(401, stock_url, machines["middleware-crm"], items)
    assert status(200, stock_url, machines["middleware-inventory"], items)["available"]
    print("PASS CRM and Inventory service-account authorization and cross-audience denial")

    order_api = ORDERS + "/api/v1/orders"
    order_request = {"customerId": "CUST-001", **items}
    key = {"Idempotency-Key": secrets.token_hex(16)}
    status(401, order_api, body=order_request, extra=key)
    status(403, order_api, inspector, order_request, key)
    accepted = status(202, order_api, customer, order_request, key)
    assert accepted["status"] == "PENDING_BILLING"
    order_url = order_api + "/" + accepted["orderId"]
    end = time.monotonic() + 45
    while time.monotonic() < end:
        order = status(200, order_url, customer)
        if order["status"] == "COMPLETED":
            break
        time.sleep(0.25)
    else:
        raise AssertionError("Order did not complete")
    assert status(202, order_api, human("order-user"), order_request, key)["orderId"] == accepted["orderId"]
    status(403, order_url, inspector)
    second_identity = PRIVATE / "phase9b-readonly-user.json"
    if second_identity.is_file():
        other = json.loads(second_identity.read_text())
        second_token = pkce_token(discovery, other["username"], other["password"])
        status(404, order_url, second_token)
        print("PASS real second order reader cannot access the owner's order")
    invoice = BILLING + "/api/v1/invoices/" + order["invoiceId"]
    status(401, invoice, customer)
    for user in ("order-user", "replay-operator", "identity-admin"):
        status(403, invoice, human(user, BILLING_CLIENT))
    assert status(200, invoice, bill_reader)["orderId"] == accepted["orderId"]
    print("PASS authenticated order, asynchronous Billing, fresh-token idempotency and inspector-only invoice lookup")

    operations = ORDERS + "/api/v1/operations/dead-letters/requests"
    status(200, operations, inspector)
    submission = {"eventId": "11111111-1111-4111-8111-111111111111", "reason": "Verify replay authorization"}
    status(401, operations + "/replay", body=submission)
    status(403, operations + "/replay", customer, submission)
    status(403, operations + "/replay", inspector, submission)
    result = status(200, operations + "/replay", replay, submission)
    assert result["status"] in {"EMPTY", "HEAD_MISMATCH", "INVALID_HEAD"}
    claims = json.loads(base64.urlsafe_b64decode(replay.split(".")[1] + "=="))
    if "--containers" in sys.argv:
        audit_content = subprocess.check_output(
            ["docker", "exec", "connectbridge-phase9c-middleware-1",
             "cat", "/var/lib/connectbridge/audit/replay.ndjson"], text=True)
    else:
        audit_content = (PRIVATE / "phase9b-replay-audit.ndjson").read_text()
    audit = [json.loads(line) for line in audit_content.splitlines()]
    assert any(row["operator"] == ISSUER + "|" + claims["sub"] and row["action"] == "REPLAY"
               and row["outcome"] == result["status"] and row["eventId"] == submission["eventId"] for row in audit)
    print("PASS explicit replay permission and durable authenticated audit actor")

    if "--identity-outage" in sys.argv:
        compose = ["docker", "compose", "--env-file", "deployment/docker/.env.phase9",
                   "-f", "deployment/docker/compose.phase9.yaml"]
        try:
            subprocess.run([*compose, "stop", "keycloak"], check=True)
            for app in (CRM, INVENTORY, BILLING, ORDERS):
                status(200, app + "/actuator/health/liveness")
                status(200, app + "/actuator/health/readiness")
            status(200, order_url, customer)
            status(202, order_api, customer, order_request, {"Idempotency-Key": secrets.token_hex(16)})
            print("PASS real Keycloak outage preserves probes and allows valid cached keys and machine tokens")
        finally:
            subprocess.run([*compose, "up", "-d", "--wait", "keycloak"], check=True)
        status(200, order_url, human("order-user"))
        print("PASS new Keycloak authentication after recovery")



if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        line = traceback.extract_tb(error.__traceback__)[-1].lineno
        detail = str(error) if isinstance(error, AssertionError) else type(error).__name__
        raise SystemExit(f"Phase 9B verification failed at line {line} ({detail}).") from None
