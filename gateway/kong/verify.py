#!/usr/bin/env python3
"""Verify the local Kong allowlist and authenticated order lifecycle."""
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "identity/keycloak"))
from provision import PRIVATE
from replay import NoRedirect
from verify import ISSUER, fetch_json, pkce_token

PROXY = "http://127.0.0.1:8088"
ORDERS = "/api/v1/orders"


def expect(code, method, path, headers=None, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(PROXY + path, body, headers or {}, method=method)
    try:
        response = build_opener(NoRedirect()).open(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        if response.status != code:
            raise AssertionError(f"{method} {path} expected {code}, received {response.status}")
        return response.headers, json.load(response)


def main():
    private = json.loads((PRIVATE / "test-identities.json").read_text())["users"]
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
    access = pkce_token(discovery, "order-user", private["order-user"])
    payload = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    trace = "phase10a-" + uuid4().hex
    headers = {"Idempotency-Key": uuid4().hex, "X-Correlation-ID": trace, "Content-Type": "application/json"}
    _, failure = expect(401, "POST", ORDERS, headers, payload)
    assert failure["correlationId"] == trace
    headers["Authorization"] = "Bearer " + access
    for invalid, error_code in [
        ({**payload, "customerId": "CUST-002"}, "CUSTOMER_INACTIVE"),
        ({**payload, "items": [{"productId": "PROD-001", "quantity": 101}]}, "INSUFFICIENT_INVENTORY"),
    ]:
        _, problem = expect(422, "POST", ORDERS, {**headers, "Idempotency-Key": uuid4().hex}, invalid)
        assert problem["errorCode"] == error_code and problem["correlationId"] == trace
    meta, accepted = expect(202, "POST", ORDERS, headers, payload)
    assert meta["X-Correlation-ID"] == trace
    location = f"{ORDERS}/{accepted['orderId']}"
    assert meta["Location"] == location
    _, replay = expect(202, "POST", ORDERS, headers, payload)
    assert replay["orderId"] == accepted["orderId"]
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        meta, order = expect(200, "GET", location, headers)
        assert meta["X-Correlation-ID"] == trace
        if order["status"] == "COMPLETED":
            assert order["invoiceId"].startswith("INV-")
            assert order["totalAmount"] == 25 and order["currency"] == "USD"
            assert order["items"] == [{"productId": "PROD-001", "quantity": 1, "unitPrice": 25}]
            break
        time.sleep(0.4)
    else:
        raise AssertionError("Billing did not complete before the verification deadline")
    print("PASS bearer authentication, correlation and idempotency headers, CRM eligibility, Inventory availability and price, and asynchronous invoice via Kong")
    for method, path in [
        ("GET", "/"), ("GET", ORDERS), ("POST", location), ("PUT", location), ("DELETE", location),
        ("HEAD", location), ("OPTIONS", ORDERS), ("GET", location + "/child"),
        ("POST", ORDERS + "/"), ("GET", "/unexpected" + location),
        ("GET", "/api/v1/customers/CUST-001"), ("GET", "/api/v1/products/PROD-001"),
        ("GET", "/api/v1/invoices/INV-test"), ("GET", "/api/v1/operations/dead-letters/requests"),
        ("GET", "/actuator/health/liveness"), ("GET", "/services"),
    ]:
        if method == "HEAD":  # HEAD responses have no body.
            try:
                build_opener(NoRedirect()).open(Request(PROXY + path, headers=headers, method=method), timeout=8)
            except HTTPError as error:
                assert error.code == 404
            else:
                raise AssertionError("HEAD unexpectedly matched a route")
        else:
            expect(404, method, path, headers)
    print("PASS unknown routes, unsupported methods, nested paths and internal endpoints rejected")


if __name__ == "__main__":
    main()
