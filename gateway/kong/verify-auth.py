#!/usr/bin/env python3
"""Verify fail-closed authentication with genuine realm-issued JWTs."""
import json
from pathlib import Path
import runpy
import time
from urllib.parse import urlencode
from uuid import uuid4

gateway = runpy.run_path(str(Path(__file__).with_name("verify.py")))
expect, orders = gateway["expect"], gateway["ORDERS"]
from provision import BILLING_CLIENT, PRIVATE
from verify import ISSUER, decode, fetch_json, pkce_token

admin_service = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                                   "identity/keycloak/verify-token-outage.py"))["admin_service"]


def claims(access):
    return json.loads(decode(access.split(".")[1]))


def main():
    second = PRIVATE / "phase9b-readonly-user.json"
    if not second.is_file():
        raise SystemExit("Cross-user verification requires the Phase 9 second-reader fixture.")
    private = json.loads((PRIVATE / "test-identities.json").read_text())["users"]
    reader = json.loads(second.read_text())
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")

    def human(name, client="cb-cli"):
        return pkce_token(discovery, name, private[name], client)

    owner = human("order-user")
    inspector = human("inspector")
    billing = human("inspector", BILLING_CLIENT)
    other = pkce_token(discovery, reader["username"], reader["password"])
    assert claims(other)["sub"] != claims(owner)["sub"]
    assert claims(other)["permissions"] == ["orders-read-own"]
    assert claims(billing)["aud"] == "cb-billing-api"
    admin = admin_service()
    record, = admin("?" + urlencode({"clientId": "cb-cli"}))
    path = "/" + record["id"]
    original = admin(path)
    attributes = original.get("attributes", {})
    try:
        admin(path, {**original, "attributes": {**attributes, "access.token.lifespan": "8"}})
        expired = human("order-user")
        expires = claims(expired)["exp"]
        assert 0 < expires - time.time() <= 8
    finally:
        # Keycloak merges client attributes. An explicit null clears an inherited override.
        restore = admin_service()
        restore(path, {**original, "attributes": {
            **attributes, "access.token.lifespan": attributes.get("access.token.lifespan"),
        }})
        assert restore(path)["attributes"].get("access.token.lifespan") == attributes.get("access.token.lifespan")
    renewed = human("order-user")
    restored = int(attributes.get("access.token.lifespan") or 300)
    assert claims(renewed)["exp"] - claims(renewed)["iat"] == restored
    time.sleep(max(0, expires - time.time() + 1))

    payload = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    correlation = "gateway-auth-" + uuid4().hex
    headers = {"Idempotency-Key": uuid4().hex, "Content-Type": "application/json",
               "X-Correlation-ID": correlation, "X-User-ID": claims(owner)["sub"],
               "X-User-Roles": "orders-submit,orders-read-own"}
    unsigned, signature = owner.rsplit(".", 1)
    tampered = unsigned + "." + ("B" if signature.startswith("A") else "A") + signature[1:]
    for access in (None, "malformed", tampered, expired, billing, inspector):
        expected = 403 if access == inspector else 401
        sent = headers if access is None else {**headers, "Authorization": "Bearer " + access}
        meta, error = expect(expected, "POST", orders, sent, payload)
        assert meta["X-Correlation-ID"] == correlation == error["correlationId"]
        challenge = meta["WWW-Authenticate"]
        assert challenge.startswith("Bearer")
        if expected == 403:
            assert "insufficient_scope" in challenge
        elif access:
            assert "invalid_token" in challenge
        assert not access or access not in json.dumps(error) + str(meta)
    _, accepted = expect(202, "POST", orders, {**headers, "Authorization": "Bearer " + owner}, payload)
    _, replay = expect(202, "POST", orders, {**headers, "Authorization": "Bearer " + renewed}, payload)
    assert replay["orderId"] == accepted["orderId"]
    expect(404, "GET", orders + "/" + accepted["orderId"], {**headers, "Authorization": "Bearer " + other})
    print("PASS authentic, missing, malformed, tampered, expired, wrong-audience, unauthorized and cross-user tokens")
    print("PASS forged identity headers, Bearer challenges, correlation, restored lifetime and renewed-token idempotency")


if __name__ == "__main__":
    main()
