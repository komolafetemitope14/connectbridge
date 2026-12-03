#!/usr/bin/env python3
"""Add Billing authorization in place. Read a short-lived admin access token from stdin."""
import getpass
import json
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from provision import BILLING_AUDIENCE, BILLING_CLIENT, INVOICE_PERMISSION, billing_client, client

ADMIN = "http://127.0.0.1:8090/admin/realms/connectbridge"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reconcile(token):
    opener = build_opener(NoRedirect())

    def request(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        with opener.open(Request(ADMIN + path, data=data, headers=headers), timeout=10) as response:
            payload = response.read()
            return json.loads(payload) if payload else None

    def ensure_client(name, definition):
        query = "/clients?" + urlencode({"clientId": name})
        matches = request(query)
        if not matches:
            request("/clients", definition)
            matches = request(query)
        assert len(matches) == 1 and matches[0]["clientId"] == name
        return matches[0]["id"]

    inspectors = request("/users?" + urlencode({"username": "inspector", "exact": "true"}))
    assert len(inspectors) == 1
    ensure_client(BILLING_AUDIENCE, client(BILLING_AUDIENCE, bearerOnly=True))
    billing = ensure_client(BILLING_CLIENT, billing_client())
    role_path = "/roles/" + INVOICE_PERMISSION
    try:
        role = request(role_path)
    except HTTPError as error:
        if error.code != 404:
            raise
        request("/roles", {"name": INVOICE_PERMISSION})
        role = request(role_path)
    for path in (f"/clients/{billing}/scope-mappings/realm",
                 f"/users/{inspectors[0]['id']}/role-mappings/realm"):
        if not any(item["id"] == role["id"] for item in request(path)):
            request(path, [role])


if __name__ == "__main__":
    try:
        secret = getpass.getpass("Realm administrator access token: ") if sys.stdin.isatty() else sys.stdin.readline().strip()
        if not secret or any(c.isspace() for c in secret):
            raise ValueError()
        reconcile(secret)
        print("Billing authorization reconciled.")
    except Exception as error:
        raise SystemExit(f"Billing realm reconciliation failed ({type(error).__name__}).") from None
