#!/usr/bin/env python3
"""Generate project-local bootstrap material once."""
import json
import os
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/phase9-keycloak"
ENV = ROOT / "deployment/docker/.env.phase9"
ROLES = {
    "order-user": ["orders-submit", "orders-read-own"],
    "inspector": ["operations-inspect", "invoice:read"],
    "replay-operator": ["operations-inspect", "messaging-replay"],
    "identity-admin": [],
}
SERVICES = {
    "middleware-crm": ("cb-crm-api", "customers-read"),
    "middleware-inventory": ("cb-inventory-api", "inventory-check"),
}
REDIRECT = "http://127.0.0.1:8091/callback"
BILLING_CLIENT = "cb-billing-cli"
BILLING_AUDIENCE = "cb-billing-api"
INVOICE_PERMISSION = "invoice:read"


def client(name, **attributes):
    return {
        "clientId": name, "enabled": True, "protocol": "openid-connect",
        "fullScopeAllowed": False, "standardFlowEnabled": False,
        "implicitFlowEnabled": False, "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": False, "defaultClientScopes": ["basic"],
        "optionalClientScopes": [], **attributes,
    }


def audience(target):
    return {
        "name": target, "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
        "config": {"included.client.audience": target, "access.token.claim": "true",
                   "id.token.claim": "false"},
    }


def scoped_roles():
    return {
        "name": "permissions", "protocol": "openid-connect",
        "protocolMapper": "oidc-usermodel-realm-role-mapper",
        "config": {"claim.name": "permissions", "multivalued": "true",
                   "jsonType.label": "String", "access.token.claim": "true",
                   "id.token.claim": "false"},
    }


def billing_client():
    return client(BILLING_CLIENT, publicClient=True, standardFlowEnabled=True,
                  redirectUris=[REDIRECT], attributes={"pkce.code.challenge.method": "S256"},
                  protocolMappers=[audience(BILLING_AUDIENCE), scoped_roles()])


def write_new(path, contents, mode=0o600):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w") as file:
        file.write(contents)


def build_realm(passwords, service_secrets):
    users = [
        {"username": name, "enabled": True, "realmRoles": roles,
         "firstName": "Local", "lastName": name, "email": f"{name}@example.invalid",
         "credentials": [{"type": "password", "value": passwords[name], "temporary": False}]}
        for name, roles in ROLES.items()
    ]
    users[-1]["clientRoles"] = {"realm-management": ["manage-users"]}
    human_permissions = sorted({role for roles in ROLES.values() for role in roles})
    clients = [
        client("cb-cli", publicClient=True, standardFlowEnabled=True, redirectUris=[REDIRECT],
               attributes={"pkce.code.challenge.method": "S256"},
               protocolMappers=[audience("cb-orders-api"), scoped_roles()]),
        billing_client(),
    ]
    clients.extend(client(name, bearerOnly=True) for name in
                   ("cb-orders-api", "cb-crm-api", "cb-inventory-api", BILLING_AUDIENCE))
    scope_mappings = [
        {"client": "cb-cli", "roles": [role for role in human_permissions if role != INVOICE_PERMISSION]},
        {"client": BILLING_CLIENT, "roles": [INVOICE_PERMISSION]},
    ]
    for name, (target, permission) in SERVICES.items():
        clients.append(client(name, secret=service_secrets[name], serviceAccountsEnabled=True,
                              protocolMappers=[audience(target), scoped_roles()]))
        users.append({"username": f"service-account-{name}", "enabled": True,
                      "serviceAccountClientId": name, "realmRoles": [permission]})
        scope_mappings.append({"client": name, "roles": [permission]})
    return {
        "realm": "connectbridge", "enabled": True, "sslRequired": "external",
        "registrationAllowed": False, "bruteForceProtected": True,
        "accessTokenLifespan": 300, "accessCodeLifespan": 60,
        "ssoSessionIdleTimeout": 900, "ssoSessionMaxLifespan": 3600,
        "revokeRefreshToken": True, "refreshTokenMaxReuse": 0,
        "roles": {"realm": [{"name": role} for role in
                  human_permissions + [permission for _, permission in SERVICES.values()]]},
        "clients": clients, "users": users, "scopeMappings": scope_mappings,
    }


def main():
    if ENV.exists() or PRIVATE.exists():
        raise SystemExit("Phase 9 bootstrap material already exists. Preserve it with the database volume.")
    PRIVATE.mkdir(parents=True, mode=0o700)
    passwords = {name: secrets.token_urlsafe(32) for name in ROLES}
    service_secrets = {name: secrets.token_urlsafe(32) for name in SERVICES}
    realm = build_realm(passwords, service_secrets)
    write_new(PRIVATE / "test-identities.json",
              json.dumps({"users": passwords, "services": service_secrets}))
    # The bind mount is read-only and the enclosing host directory is private.
    write_new(PRIVATE / "connectbridge-realm.json", json.dumps(realm), 0o444)
    write_new(ENV, "".join(f"PHASE9_{name}_PASSWORD={secrets.token_urlsafe(32)}\n"
                          for name in ("DB", "DB_ADMIN", "ADMIN")))
    print("Phase 9 bootstrap material generated.")


if __name__ == "__main__":
    main()
