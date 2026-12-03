#!/usr/bin/env python3
"""Verify local OIDC flows without writing credentials, tokens or payloads."""
import base64
import hashlib
from html.parser import HTMLParser
from http.cookiejar import CookieJar, DefaultCookiePolicy
import json
import secrets
import time
import traceback
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from provision import (
    BILLING_AUDIENCE, BILLING_CLIENT, INVOICE_PERMISSION, PRIVATE, REDIRECT, ROLES, SERVICES, write_new,
)

ISSUER = "http://127.0.0.1:8090/realms/connectbridge"


class CallbackHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl)._replace(query="", fragment="").geturl() == REDIRECT:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LoginForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form" and attributes.get("id") == "kc-form-login":
            self.action = attributes["action"]


def post(url, data):
    return Request(url, data=urlencode(data).encode())


def fetch_json(url):
    with build_opener().open(url, timeout=10) as response:
        return json.load(response)


def pkce_token(discovery, name, password, client_id="cb-cli"):
    policy = DefaultCookiePolicy(secure_protocols=("https", "http"))
    browser = build_opener(HTTPCookieProcessor(CookieJar(policy)), CallbackHandler())
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(24)
    query = urlencode({
        "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
        "scope": "openid", "code_challenge": challenge.rstrip(b"=").decode(),
        "code_challenge_method": "S256", "state": state,
    })
    with browser.open(discovery["authorization_endpoint"] + "?" + query, timeout=10) as response:
        form = LoginForm()
        form.feed(response.read().decode())
    assert form.action and form.action.startswith(ISSUER + "/login-actions/")
    try:
        with browser.open(post(form.action, {"username": name, "password": password}), timeout=10):
            raise ValueError("Expected a callback")
    except HTTPError as response:
        callback = response.headers.get("Location", "")
        assert response.code in (302, 303) and callback.split("?")[0] == REDIRECT
        result = parse_qs(urlsplit(callback).query)
        assert result["state"] == [state]
    payload = {"grant_type": "authorization_code", "client_id": client_id,
               "redirect_uri": REDIRECT, "code": result["code"][0], "code_verifier": verifier}
    return token(discovery, payload)


def token(discovery, payload):
    with build_opener().open(post(discovery["token_endpoint"], payload), timeout=10) as response:
        return json.load(response)["access_token"]


def decode(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def check(access_token, keys, client, audience, permissions):
    header, claims, signature = access_token.split(".")
    metadata = json.loads(decode(header))
    assert metadata["alg"] == "RS256"
    jwk = next(key for key in keys if key["kid"] == metadata["kid"])
    public_key = rsa.RSAPublicNumbers(
        int.from_bytes(decode(jwk["e"]), "big"), int.from_bytes(decode(jwk["n"]), "big")
    ).public_key()
    public_key.verify(decode(signature), f"{header}.{claims}".encode(),
                      padding.PKCS1v15(), hashes.SHA256())
    fields = json.loads(decode(claims))
    assert fields["iss"] == ISSUER and fields["azp"] == client and fields["sub"]
    audiences = fields["aud"] if isinstance(fields["aud"], list) else [fields["aud"]]
    assert audiences == [audience]
    assert set(fields.get("permissions", [])) == set(permissions)
    assert fields["iat"] <= time.time() < fields["exp"]
    assert fields["exp"] - fields["iat"] == 300
    return fields["sub"], metadata["kid"]


def reject(url, statuses):
    try:
        with build_opener(CallbackHandler()).open(url, timeout=10):
            raise ValueError("Unexpectedly accepted OIDC request")
    except HTTPError as response:
        if response.code in (302, 303):
            location = urlsplit(response.headers["Location"])
            assert "error" in parse_qs(location.query or location.fragment)
        else:
            assert response.code in statuses


def check_policy(discovery, password):
    authorization = discovery["authorization_endpoint"]
    base = {"client_id": "cb-cli", "redirect_uri": REDIRECT, "scope": "openid"}
    reject(authorization + "?" + urlencode({**base, "response_type": "code"}), (400,))
    reject(authorization + "?" + urlencode({
        **base, "response_type": "code", "redirect_uri": REDIRECT + "/extra",
    }), (400,))
    reject(authorization + "?" + urlencode({
        **base, "response_type": "token", "nonce": secrets.token_urlsafe(32),
    }), (400,))
    for grant in ("password", "client_credentials"):
        reject(post(discovery["token_endpoint"], {
            "grant_type": grant, "client_id": "cb-cli", "username": "order-user",
            "password": password,
        }), (400, 401))
    print("PASS missing PKCE, mismatched redirect, implicit flow, password grant and public client credentials rejected")


def main():
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
    assert discovery["issuer"] == ISSUER and discovery["jwks_uri"].startswith(ISSUER + "/")
    keys = fetch_json(discovery["jwks_uri"])["keys"]
    private = json.loads((PRIVATE / "test-identities.json").read_text())
    check_policy(discovery, private["users"]["order-user"])
    evidence = {}
    for user, roles in ROLES.items():
        evidence[user] = check(pkce_token(discovery, user, private["users"][user]),
                               keys, "cb-cli", "cb-orders-api", set(roles) - {INVOICE_PERMISSION})
        print(f"PASS authorization code + PKCE, signature, issuer, audience, expiry, permissions ({user})")
        billing = pkce_token(discovery, user, private["users"][user], BILLING_CLIENT)
        check(billing, keys, BILLING_CLIENT, BILLING_AUDIENCE, set(roles) & {INVOICE_PERMISSION})
        print(f"PASS Billing audience and scoped permissions ({user})")
    for client, (audience, permission) in SERVICES.items():
        access_token = token(discovery, {"grant_type": "client_credentials", "client_id": client,
                                         "client_secret": private["services"][client]})
        evidence[client] = check(access_token, keys, client, audience, [permission])
        print(f"PASS client credentials, signature, issuer, audience, expiry, permissions ({client})")
    proof = PRIVATE / "persistence-proof.json"
    if proof.exists():
        assert json.loads(proof.read_text()) == {name: list(ids) for name, ids in evidence.items()}
        print("PASS principal subjects and signing key match saved baseline")
    else:
        write_new(proof, json.dumps(evidence))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        line = traceback.extract_tb(error.__traceback__)[-1].lineno
        raise SystemExit(f"Phase 9 OIDC verification failed ({type(error).__name__}, line {line}).") from None
