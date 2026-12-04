#!/usr/bin/env python3
"""Prepare private Kubernetes bootstrap credentials or validate synthetic Secret schemas."""
import argparse
import base64
import importlib.util
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/phase11-kind"
BUNDLE = PRIVATE / "bootstrap.json"
KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge"]


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    imported = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(imported)
    return imported


def secret(namespace, name, entries):
    return {"apiVersion": "v1", "kind": "Secret", "metadata": {
        "namespace": f"connectbridge-{namespace}", "name": name,
    }, "type": "Opaque", "immutable": True,
        "data": {key: base64.b64encode(value.encode()).decode() for key, value in entries.items()},
    }


def build_bundle(synthetic=False):
    identity = module(ROOT / "identity/keycloak/provision.py")
    broker = module(ROOT / "messaging/rabbitmq/generate-local.py")

    def value(label):
        return f"fixture-{label}" if synthetic else secrets.token_urlsafe(32)

    users = {name: value(name) for name in identity.ROLES}
    machine = {name: value(name) for name in identity.SERVICES}
    rabbit = {f"CB_RABBIT_{name.upper()}_PASSWORD": value(f"rabbit-{name}")
              for name in ("billing", "middleware", "operator")}
    postgres = {"POSTGRES_PASSWORD": value("postgres-admin")}
    identity_db = value("identity-db-owner")
    objects = []
    for name in ("crm", "inventory", "billing", "middleware"):
        app, migration = value(f"{name}-app"), value(f"{name}-migration")
        postgres[f"CB_{name.upper()}_APP_PASSWORD"] = app
        postgres[f"CB_{name.upper()}_MIGRATION_PASSWORD"] = migration
        entries = {"CB_DB_PASSWORD": app, "CB_MIGRATION_PASSWORD": migration}
        if name in ("billing", "middleware"):
            entries["CB_RABBIT_PASSWORD"] = rabbit[f"CB_RABBIT_{name.upper()}_PASSWORD"]
        if name == "middleware":
            entries.update({
                "CONNECTBRIDGE_CRM_CLIENT_SECRET": machine["middleware-crm"],
                "CONNECTBRIDGE_INVENTORY_CLIENT_SECRET": machine["middleware-inventory"],
                "CONNECTBRIDGE_REPLAY_BROKER_PASSWORD": rabbit["CB_RABBIT_OPERATOR_PASSWORD"],
            })
        objects.append(secret("app", f"{name}-credentials", entries))

    objects.extend([
        secret("data", "postgresql-credentials", postgres),
        secret("identity", "identity-db-credentials", {
            "POSTGRES_PASSWORD": value("identity-db-admin"), "KEYCLOAK_DB_PASSWORD": identity_db,
        }),
        secret("identity", "keycloak-credentials", {
            "KC_DB_PASSWORD": identity_db, "KC_BOOTSTRAP_ADMIN_PASSWORD": value("keycloak-admin"),
        }),
        secret("identity", "keycloak-realm", {
            "connectbridge-realm.json": json.dumps(identity.build_realm(users, machine)),
        }),
        secret("messaging", "rabbitmq-definitions", {
            "connectbridge-definitions.json": json.dumps(broker.build_definitions(rabbit, 2000)),
        }),
    ])
    return {"users": users, "services": machine, "objects": objects}


def require_private(path, kind):
    info = path.lstat()
    if not kind(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
        raise SystemExit(f"Expected a private, current-user-owned path at {path}")


def prepare():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    require_private(PRIVATE, stat.S_ISDIR)
    if os.path.lexists(BUNDLE):
        raise SystemExit("Bootstrap bundle already exists. Keep it with the initialized volumes.")
    with tempfile.NamedTemporaryFile(mode="w", dir=PRIVATE) as candidate:
        json.dump(build_bundle(), candidate)
        candidate.flush()
        os.link(candidate.name, BUNDLE)
    print(f"Generated private credentials at {BUNDLE.relative_to(ROOT)}")


def provision(objects, dry_run):
    args = KUBE + ["apply", "--server-side", "--field-manager=connectbridge-bootstrap"]
    if dry_run:
        args.append("--dry-run=server")
    for obj in objects:
        # Keep API output private even on failure, since validation errors can quote input.
        result = subprocess.run(args + ["-f", "-", "-o", "name"], input=json.dumps(obj),
                                text=True, capture_output=True)
        name = obj["metadata"]["name"]
        if result.returncode:
            raise SystemExit(f"{name}: Kubernetes rejected the Secret request. Check context, "
                             "RBAC, field ownership, and immutable bootstrap state.")
        print(f"{name}: {'server dry run' if dry_run else 'applied'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "apply", "validate-synthetic"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action == "validate-synthetic":
        provision(build_bundle(synthetic=True)["objects"], dry_run=True)
    else:
        require_private(PRIVATE, stat.S_ISDIR)
        require_private(BUNDLE, stat.S_ISREG)
        provision(json.loads(BUNDLE.read_text())["objects"], dry_run=False)


if __name__ == "__main__":
    main()
