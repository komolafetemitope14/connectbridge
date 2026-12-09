#!/usr/bin/env python3
"""Provision or reconcile scoped exporter logins for the two local Kind databases."""

import base64
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge", "--request-timeout=20s"]
METRICS = "connectbridge-metrics"
TARGETS = ROOT / "deployment/helm/connectbridge-metrics/files/targets.yaml"


def invoke(*args, data=None):
    result = subprocess.run([*KUBE, *args], input=data, text=True, capture_output=True, timeout=35)
    if result.returncode:
        raise SystemExit(f"Database metrics provisioning failed during {args[2]} in {args[1]}")
    return result.stdout


def scram(password):
    salt = secrets.token_bytes(16)
    iterations = 4096
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    client_key = hmac.digest(salted, b"Client Key", "sha256")
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.digest(salted, b"Server Key", "sha256")
    salt, stored_key, server_key = [base64.b64encode(value).decode() for value in (salt, stored_key, server_key)]
    return f"SCRAM-SHA-256${iterations}:{salt}${stored_key}:{server_key}"


def provision(target):
    service, profile, user = (target[key] for key in ("name", "profile", "username"))
    if not re.fullmatch(r"cb_metrics_[a-z]+", user):
        raise SystemExit("Invalid exporter role name")
    secret_name = service + "-exporter-credentials"
    current = invoke("-n", METRICS, "get", "secret", secret_name, "-o", "json", "--ignore-not-found")
    if current:
        password = base64.b64decode(json.loads(current)["data"]["password"], validate=True).decode()
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,}", password):
            raise SystemExit(f"Invalid existing exporter credential for {service}")
    else:
        password = secrets.token_urlsafe(36)
        secret = dict(apiVersion="v1", kind="Secret", metadata=dict(name=secret_name, namespace=METRICS),
                      type="Opaque", stringData={"password": password})
        invoke("-n", METRICS, "create", "-f", "-", data=json.dumps(secret))

    administrator = {"data": "connectbridge_admin", "identity": "identity_db_admin"}[profile]
    sql = f"""
BEGIN;
SET LOCAL log_statement = 'none';
SET LOCAL log_min_error_statement = 'panic';
DO $provision$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{user}') THEN
        CREATE ROLE {user};
    END IF;
END
$provision$;
ALTER ROLE {user} WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    CONNECTION LIMIT 3 PASSWORD '{scram(password)}';
ALTER ROLE {user} SET statement_timeout = '4s';
ALTER ROLE {user} SET default_transaction_read_only = 'on';
GRANT pg_monitor TO {user};
GRANT CONNECT ON DATABASE postgres TO {user};
DO $verify$
BEGIN
    IF EXISTS (SELECT FROM pg_database
               WHERE datallowconn AND datname <> 'postgres' AND has_database_privilege('{user}', oid, 'CONNECT'))
       OR (SELECT count(*) FROM pg_auth_members WHERE member = '{user}'::regrole) <> 1
       OR EXISTS (SELECT FROM pg_auth_members WHERE member = '{user}'::regrole AND admin_option)
       OR EXISTS (SELECT FROM pg_database WHERE datdba = '{user}'::regrole)
       OR EXISTS (SELECT FROM pg_class WHERE relowner = '{user}'::regrole)
       OR has_database_privilege('{user}', 'postgres', 'CREATE,TEMP')
       OR has_schema_privilege('{user}', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'Exporter grants exceed the reviewed database scope';
    END IF;
END
$verify$;
COMMIT;
"""
    invoke("-n", f"connectbridge-{profile}", "exec", "-i", f"deployment/{service}", "--",
           "psql", "-Xq", "-v", "ON_ERROR_STOP=1", "-U", administrator, "-d", "postgres", data=sql)
    print(f"{service}: dedicated SCRAM login, postgres CONNECT and pg_monitor verified")


def main():
    node = invoke("-n", METRICS, "get", "nodes", "-o", "name").strip()
    if node != "node/connectbridge-control-plane":
        raise SystemExit("Expected the dedicated single-node Kind cluster")
    targets = yaml.safe_load(TARGETS.read_text())["databases"]
    if len(targets) != 2 or {item["name"] for item in targets} != {"postgresql", "identity-db"}:
        raise SystemExit("Unexpected database exporter inventory")
    for target in targets:
        provision(target)


if __name__ == "__main__":
    main()
