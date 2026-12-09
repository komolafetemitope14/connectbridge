#!/usr/bin/env python3
"""Verify the running Kind identity and Kong endpoints using private local fixtures."""
import argparse
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPResponse
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "identity/keycloak"))
from provision import BILLING_AUDIENCE, BILLING_CLIENT, INVOICE_PERMISSION, ROLES, SERVICES
from verify import ISSUER, check, check_policy, fetch_json, pkce_token, token

KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge"]


def kube(namespace, *args):
    return subprocess.check_output(KUBE + ["-n", f"connectbridge-{namespace}", *args],
                                   text=True, timeout=20).strip()


@contextmanager
def forward(namespace, service, local, remote):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", local))
    process = subprocess.Popen(KUBE + ["-n", f"connectbridge-{namespace}", "port-forward",
                                       "--address", "127.0.0.1", f"svc/{service}", f"{local}:{remote}"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            if process.poll() is not None:
                raise AssertionError(f"Port-forward exited for {service}")
            try:
                with socket.create_connection(("127.0.0.1", local), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise AssertionError(f"Port-forward never opened for {service}")
        yield
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def discovery():
    document = fetch_json(ISSUER + "/.well-known/openid-configuration")
    assert document["issuer"] == ISSUER
    assert document["jwks_uri"] == ISSUER + "/protocol/openid-connect/certs"
    return document


def identity(private):
    document = discovery()
    keys = fetch_json(document["jwks_uri"])["keys"]
    check_policy(document, private["users"]["order-user"])
    for user, roles in ROLES.items():
        check(pkce_token(document, user, private["users"][user]), keys,
              "cb-cli", "cb-orders-api", set(roles) - {INVOICE_PERMISSION})
        check(pkce_token(document, user, private["users"][user], BILLING_CLIENT), keys,
              BILLING_CLIENT, BILLING_AUDIENCE, set(roles) & {INVOICE_PERMISSION})
        print(f"PASS PKCE, signature, exact issuer, audiences, expiry and permissions for {user}")
    for client, (audience, permission) in SERVICES.items():
        machine = token(document, {"grant_type": "client_credentials", "client_id": client,
                                   "client_secret": private["services"][client]})
        check(machine, keys, client, audience, [permission])
        print(f"PASS machine grant and verified claims for {client}")


def internal_identity(document):
    # Use the real Middleware Pod's network labels and Secret-backed credentials.
    script = r"""set -eu
    host=keycloak.connectbridge-identity.svc.cluster.local
    path=/realms/connectbridge
    exec 3<>"/dev/tcp/$host/8080"
    if [[ "$1" == discovery ]]; then
        printf 'GET %s/.well-known/openid-configuration HTTP/1.1\r\nHost: %s:8080\r\nConnection: close\r\n\r\n' "$path" "$host" >&3
    elif [[ "$1" == jwks ]]; then
        printf 'GET %s/protocol/openid-connect/certs HTTP/1.1\r\nHost: %s:8080\r\nConnection: close\r\n\r\n' "$path" "$host" >&3
    else
        case "$1" in
            middleware-crm) secret=$CONNECTBRIDGE_CRM_CLIENT_SECRET ;;
            middleware-inventory) secret=$CONNECTBRIDGE_INVENTORY_CLIENT_SECRET ;;
            *) exit 2 ;;
        esac
        body="grant_type=client_credentials&client_id=$1&client_secret=$secret"
        printf 'POST %s/protocol/openid-connect/token HTTP/1.1\r\nHost: %s:8080\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: %s\r\nConnection: close\r\n\r\n%s' "$path" "$host" "${#body}" "$body" >&3
    fi
    cat <&3"""

    def from_middleware(action):
        reply = subprocess.check_output(KUBE + ["-n", "connectbridge-app", "exec", "deploy/middleware",
                                                "-c", "middleware", "--", "timeout", "8", "bash",
                                                "-ec", script, "_", action], timeout=15)
        response = HTTPResponse(SimpleNamespace(makefile=lambda *_: BytesIO(reply)))
        response.begin()
        assert response.status == 200, (action, response.status)
        return json.loads(response.read())

    internal = from_middleware("discovery")
    assert internal["issuer"] == ISSUER
    keys = from_middleware("jwks")["keys"]
    assert {item["kid"] for item in keys} == {item["kid"] for item in fetch_json(document["jwks_uri"])["keys"]}
    for client, (audience, permission) in SERVICES.items():
        check(from_middleware(client)["access_token"], keys, client, audience, [permission])
    print("PASS internal discovery, matching signing keys and scoped machine grants from Middleware")


def sql(database, statement):
    return kube("data", "exec", "deploy/postgresql", "-c", "postgresql", "--",
                "psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-U", "connectbridge_admin",
                "-d", f"cb_{database}", "-c", statement)


def direct(port, path, access, expected):
    conn = HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        conn.request("GET", path, headers={"Authorization": "Bearer " + access} if access else {})
        response = conn.getresponse()
        assert response.status == expected, (path, expected, response.status)
        return json.loads(response.read())
    finally:
        conn.close()


def kong_socket_controls(private_metrics=False):
    with socket.create_connection(("127.0.0.1", 8088), timeout=4) as connection:
        connection.sendall(b"GET /api/v1/orders HTTP/1.1\r\nHost: localhost\r\n")
        rows = kube("gateway", "exec", "deploy/kong", "-c", "kong", "--", "cat",
                    "/proc/net/tcp", "/proc/net/tcp6")
        peers = set()
        listeners = set()
        for line in rows.splitlines():
            if line.lstrip().startswith("sl"):
                continue
            _, local, remote, state, *_ = line.split()
            address, port = local.split(":")
            if state == "0A":
                listeners.add((address, int(port, 16)))
            elif state == "01" and int(port, 16) == 8000:
                peers.add(remote.split(":")[0])
        status_address = "00000000" if private_metrics else "0100007F"
        assert listeners == {("00000000", 8000), (status_address, 8100)}, listeners
        assert any(address.endswith("0100007F") for address in peers), peers
    status = "NetworkPolicy-scoped status" if private_metrics else "loopback health"
    print(f"PASS Kong exposes only proxy and {status} TCP listeners and sees a loopback port-forward peer")


def rate_limits(expect, raw, orders, headers, payload, order_id):
    content = json.dumps(payload).encode()
    trace = headers["X-Correlation-ID"]
    for method, path, limit in (("POST", orders, 20),
                                ("GET", f"{orders}/ORD-{uuid4()}", 120)):
        for attempt in range(limit * 2 + 1):
            forwarded = {**headers, "X-Forwarded-For": f"192.0.2.{1 + attempt % 250}"}
            status, meta, _ = raw(method, path, list(forwarded.items()),
                                  content if method == "POST" else None)
            assert meta["X-Correlation-ID"] == trace
            if status == 429:
                break
            assert status == (202 if method == "POST" else 404)
            assert int(meta["X-RateLimit-Limit-Minute"]) == limit
        else:
            raise AssertionError(f"{method} rate limit not enforced")
        assert 0 <= int(meta["Retry-After"]) <= 60
        print(f"PASS {method} {limit}/min limit despite changing forwarded IP headers", flush=True)
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "1"


def recovery(expect, raw, orders, headers, order_id):
    namespace = "app"
    path = f"{orders}/{order_id}"
    claim = ("get", "pvc", "middleware", "-o", "jsonpath={.metadata.uid}/{.spec.volumeName}")
    volume = kube(namespace, *claim)
    audit = ("exec", "deploy/middleware", "-c", "middleware", "--", "sha256sum",
             "/var/lib/connectbridge/audit/replay.ndjson")
    journal = kube(namespace, *audit)
    assert "/" in volume and not volume.endswith("/")
    try:
        kube(namespace, "scale", "deploy/middleware", "--replicas=0")
        label = "app.kubernetes.io/name=middleware"
        for _ in range(40):
            if not kube(namespace, "get", "pods", "-l", label, "-o", "name"):
                break
            time.sleep(1)
        else:
            raise AssertionError("Middleware Pod did not terminate")
        status, metadata, body = raw("GET", path, list(headers.items()))
        assert status in {502, 503, 504}, status
        assert metadata["X-Correlation-ID"] == headers["X-Correlation-ID"]
        assert headers["Authorization"].encode() not in body
        print(f"PASS Kong returned correlated HTTP {status} while Middleware was down", flush=True)
    finally:
        kube(namespace, "scale", "deploy/middleware", "--replicas=1")
        subprocess.run(KUBE + ["-n", "connectbridge-app", "rollout", "status", "deploy/middleware",
                               "--timeout=125s"], check=True, timeout=135)
    assert kube(namespace, *claim) == volume
    assert kube(namespace, *audit) == journal
    for _ in range(10):
        try:
            _, order = expect(200, "GET", path, headers)
            assert order["status"] == "COMPLETED"
            break
        except AssertionError:
            time.sleep(1)
    else:
        raise AssertionError("Recovered order was unavailable through Kong")
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "1"
    print("PASS controlled Middleware outage and recovery, retained audit claim and one persisted invoice")


def gateway(private, test_recovery=False):
    lifecycle = runpy.run_path(str(ROOT / "gateway/kong/verify.py"))
    controls = runpy.run_path(str(ROOT / "gateway/kong/verify-controls.py"))
    expect, orders = lifecycle["expect"], lifecycle["ORDERS"]
    raw = controls["raw"]
    document = discovery()
    users = private["users"]
    access = pkce_token(document, "order-user", users["order-user"])
    inspector = pkce_token(document, "inspector", users["inspector"])
    billing = pkce_token(document, "inspector", users["inspector"], BILLING_CLIENT)
    key = uuid4().hex
    trace = "phase11-" + uuid4().hex
    headers = {"Idempotency-Key": key, "X-Correlation-ID": trace, "Content-Type": "application/json"}
    payload = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    unsigned, signature = access.rsplit(".", 1)
    tampered = unsigned + "." + ("B" if signature.startswith("A") else "A") + signature[1:]
    for credential, status in ((None, 401), ("malformed", 401), (tampered, 401),
                               (billing, 401), (inspector, 403)):
        auth = {"Authorization": "Bearer " + credential} if credential else {}
        meta, error = expect(status, "POST", orders, {**headers, **auth}, payload)
        assert meta["X-Correlation-ID"] == error["correlationId"] == trace
        assert meta["WWW-Authenticate"].startswith("Bearer")
    headers["Authorization"] = "Bearer " + access
    for invalid, code in [
        ({**payload, "customerId": "CUST-002"}, "CUSTOMER_INACTIVE"),
        ({**payload, "items": [{"productId": "PROD-001", "quantity": 101}]}, "INSUFFICIENT_INVENTORY"),
    ]:
        _, problem = expect(422, "POST", orders, {**headers, "Idempotency-Key": uuid4().hex}, invalid)
        assert problem["errorCode"] == code
    meta, order = expect(202, "POST", orders, headers, payload)
    order_id = "ORD-" + str(UUID(order["orderId"].removeprefix("ORD-")))
    assert meta["Location"] == f"{orders}/{order_id}" and meta["X-Correlation-ID"] == trace
    _, replay = expect(202, "POST", orders, headers, payload)
    assert replay["orderId"] == order_id
    for _ in range(50):
        meta, order = expect(200, "GET", f"{orders}/{order_id}", headers)
        assert meta["X-Correlation-ID"] == trace
        if order["status"] == "COMPLETED":
            break
        time.sleep(0.5)
    else:
        raise AssertionError("Billing did not complete on time")
    assert order["totalAmount"] == 25 and order["currency"] == "USD"
    assert order["items"] == [{"productId": "PROD-001", "quantity": 1, "unitPrice": 25}]
    assert re.fullmatch(r"INV-[A-Za-z0-9-]+", order["invoiceId"])
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "1"
    assert sql("middleware", f"SELECT count(*) FROM idempotency_records WHERE idempotency_key='{key}'") == "1"
    for service in ("middleware", "billing"):
        assert sql(service, f"SELECT DISTINCT correlation_id FROM outbox_events WHERE payload->>'orderId'='{order_id}'") == trace
    print("PASS authentication, authorization, CRM eligibility, stock and pricing, asynchronous COMPLETED "
          "order, outbox correlation, stable idempotency and one persisted invoice")
    for method, path in (("GET", orders), ("PUT", f"{orders}/{order_id}"), ("GET", f"{orders}/{order_id}/more"),
                         ("POST", orders + "/"), ("GET", "/actuator/health/liveness"), ("GET", "/services"),
                         ("GET", "/api/v1/operations/dead-letters/requests")):
        expect(404, method, path, headers)
    big = b"x" * (64 * 1024 + 1)
    for chunked in (False, True):
        body = iter((big[:32768], big[32768:])) if chunked else big
        status, reply, _ = raw("POST", orders, list(headers.items()), body, chunked)
        assert status == 413 and reply["X-Correlation-ID"] == trace
    status, reply, problem = raw("POST", orders, list({**headers, "X-Correlation-ID": "invalid value"}.items()),
                                 json.dumps(payload).encode())
    assert status == 400 and json.loads(problem)["correlationId"] == reply["X-Correlation-ID"]
    print("PASS route allowlist, body size controls and correlation rejection")
    with forward("app", "billing", 8083, 8080):
        invoice = direct(8083, f"/api/v1/invoices/{order['invoiceId']}", billing, 200)
        assert invoice["orderId"] == order_id and invoice["totalAmount"] == 25
        direct(8083, f"/api/v1/invoices/{order['invoiceId']}", access, 401)
    with forward("app", "middleware", 8084, 8080):
        path = "/api/v1/operations/dead-letters/requests"
        direct(8084, path, None, 401)
        direct(8084, path, access, 403)
        assert direct(8084, path, inspector, 200)["status"] == "EMPTY"
    mode = kube("app", "exec", "deploy/middleware", "-c", "middleware", "--", "stat",
                "-c", "%a %u:%g", "/var/lib/connectbridge/audit")
    assert mode == "700 10001:10001"
    audit = kube("app", "exec", "deploy/middleware", "-c", "middleware", "--", "tail", "-n", "2",
                 "/var/lib/connectbridge/audit/replay.ndjson")
    entries = [json.loads(line) for line in audit.splitlines()]
    assert [entry["outcome"] for entry in entries] == ["STARTED", "EMPTY"]
    assert all(entry["action"] == "INSPECT" and entry["operator"].startswith(ISSUER + "|") for entry in entries)

    print("PASS Billing audience and authorized operational inspection")
    if test_recovery:
        recovery(expect, raw, orders, headers, order_id)
    rate_limits(expect, raw, orders, headers, payload, order_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=["identity", "gateway"])
    parser.add_argument("--private-metrics", action="store_true", help="expect the private Kong metrics status listener")
    parser.add_argument("--recovery", action="store_true", help="briefly scale Middleware to zero and restore it")
    args = parser.parse_args()
    private = json.loads((ROOT / "data/phase11-kind/bootstrap.json").read_text())
    with forward("identity", "keycloak", 8090, 8080):
        if args.check == "identity":
            identity(private)
        else:
            with forward("gateway", "kong", 8088, 8000):
                kong_socket_controls(args.private_metrics)
                internal_identity(discovery())
                gateway(private, args.recovery)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        location = traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(f"Runtime verification failed ({type(error).__name__}, "
                         f"{Path(location.filename).name}:{location.lineno})") from None
