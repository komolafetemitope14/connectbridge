#!/usr/bin/env python3
"""Record the Kind API allowlist and provision the local Grafana admin Secret."""

import argparse
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "connectbridge-observability"
SECRET = "connectbridge-grafana-admin"
RUNTIME = ROOT / "data/phase13-kind"
KUBE = [
    "kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
    "--context", "kind-connectbridge", "--request-timeout=15s",
]


def kubectl(namespace, *args):
    return subprocess.check_output([*KUBE, "-n", namespace, *args], text=True, timeout=25)


def api_values():
    service = json.loads(kubectl("default", "get", "service", "kubernetes", "-o", "json"))["spec"]
    port, = [item["port"] for item in service["ports"] if item["name"] == "https"]
    slices = json.loads(kubectl(
        "default", "get", "endpointslices", "-l", "kubernetes.io/service-name=kubernetes", "-o", "json",
    ))["items"]
    endpoint, = [
        (address, endpoint_port["port"])
        for item in slices
        if item["addressType"] == "IPv4"
        for endpoint_port in item["ports"]
        if endpoint_port["name"] == "https"
        for backend in item["endpoints"]
        if backend["conditions"].get("ready", True)
        for address in backend["addresses"]
    ]
    return {"kubernetesAPI": {
        "serviceIP": str(IPv4Address(service["clusterIP"])), "servicePort": port,
        "endpointIP": str(IPv4Address(endpoint[0])), "endpointPort": endpoint[1],
    }}


def bootstrap():
    exists = kubectl(NAMESPACE, "get", "secret", SECRET, "--ignore-not-found", "-o", "name").strip()
    files = {key: RUNTIME / key for key in ("admin-password", "secret-key")}
    if exists and not all(path.is_file() for path in files.values()):
        raise SystemExit("The Grafana Secret exists. Recover its local credential files before continuing.")
    for path in files.values():
        if not path.exists():
            with path.open("x") as stream:
                stream.write(secrets.token_urlsafe(36))
        if path.is_symlink() or stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise SystemExit(f"Require a private regular file at {path.relative_to(ROOT)}")
    if not exists:
        kubectl(NAMESPACE, "create", "secret", "generic", SECRET, *(
            f"--from-file={key}={path}" for key, path in files.items()
        ))
    print(f"Grafana bootstrap Secret available in {NAMESPACE}; local files reside in {RUNTIME.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-admin", action="store_true", help="also create the Grafana Secret if absent")
    args = parser.parse_args()
    os.umask(0o077)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    if RUNTIME.is_symlink() or stat.S_IMODE(RUNTIME.stat().st_mode) != 0o700:
        raise SystemExit("Require a private data/phase13-kind directory")
    path = RUNTIME / "api-values.json"
    path.write_text(json.dumps(api_values(), indent=2) + "\n")
    print(path.relative_to(ROOT))
    if args.bootstrap_admin:
        bootstrap()


if __name__ == "__main__":
    main()
