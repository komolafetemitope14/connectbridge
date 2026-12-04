#!/usr/bin/env python3
"""Exercise ingress and egress enforcement with two automatically expiring BusyBox jobs."""
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge", "--namespace", "connectbridge-app"]
LABEL = "connectbridge.io/network-canary"


def kubectl(*args, document=None):
    result = subprocess.run(KUBE + list(args), input=json.dumps(document) if document else None,
                            text=True, stdout=subprocess.PIPE, check=True, timeout=45)
    return result.stdout.strip()


def start_job(name, role, command):
    labels = {LABEL: name, "role": role}
    job = json.loads(kubectl("create", "-f", "-", "-o", "json", document={
        "apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": f"{name}-{role}"},
        "spec": {
            "activeDeadlineSeconds": 150, "ttlSecondsAfterFinished": 0, "backoffLimit": 0,
            "template": {"metadata": {"labels": labels}, "spec": {
                "restartPolicy": "Never", "automountServiceAccountToken": False,
                "securityContext": {"runAsNonRoot": True, "runAsUser": 65534,
                                    "seccompProfile": {"type": "RuntimeDefault"}},
                "containers": [{
                    "name": "canary", "image": "docker.io/library/busybox:1.37.0",
                    "imagePullPolicy": "Never", "command": command,
                    "securityContext": {"allowPrivilegeEscalation": False,
                                        "capabilities": {"drop": ["ALL"]}},
                    "resources": {"requests": {"cpu": "5m", "memory": "4Mi"},
                                  "limits": {"cpu": "50m", "memory": "16Mi"}},
                }],
            }},
        },
    }))
    selector = f"{LABEL}={name},role={role}"
    kubectl("wait", "--for=create", "pod", "-l", selector, "--timeout=20s")
    kubectl("wait", "--for=condition=Ready", "pod", "-l", selector, "--timeout=30s")
    pod = json.loads(kubectl("get", "pod", "-l", selector, "-o", "json"))["items"][0]
    return job["metadata"], pod


def selector(name, role):
    return {"matchLabels": {LABEL: name, "role": role}}


def check(client, address, allowed):
    for _ in range(6):
        result = subprocess.run(KUBE + ["exec", client, "--", "sh", "-c",
                                        'wget -T 2 -qO- "$1" || exit 43',
                                        "canary", f"http://{address}:8080/"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=7)
        if allowed and result.returncode == 0 and result.stdout == "connectbridge-canary\n":
            return
        if not allowed and result.returncode == 43 and not result.stdout:
            return
        time.sleep(1)
    raise SystemExit(f"Unexpected canary connection result (expected allowed={allowed})")


def policy(name, owner, target, direction, rules):
    kubectl("apply", "--server-side", "-f", "-", document={
        "apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
        "metadata": {"name": f"{name}-{direction.lower()}", "ownerReferences": [
            {"apiVersion": "batch/v1", "kind": "Job", "name": owner["name"], "uid": owner["uid"]}
        ]},
        "spec": {"podSelector": selector(name, target), "policyTypes": [direction],
                 direction.lower(): rules},
    })


def main():
    name = f"phase11-{uuid4().hex[:8]}"
    server_owner, server = start_job(name, "server", [
        "sh", "-ec", "mkdir /tmp/www; echo connectbridge-canary >/tmp/www/index.html; "
                     "exec httpd -f -p 8080 -h /tmp/www",
    ])
    client_owner, client = start_job(name, "client", ["sleep", "145"])
    client_name, server_ip = client["metadata"]["name"], server["status"]["podIP"]
    check(client_name, server_ip, True)
    print("Baseline Pod IP connection passed", flush=True)
    policy(name, server_owner, "server", "Ingress", [])
    check(client_name, server_ip, False)
    print("Ingress deny passed", flush=True)
    policy(name, server_owner, "server", "Ingress", [
        {"from": [{"podSelector": selector(name, "client")}], "ports": [{"port": 8080}]}
    ])
    check(client_name, server_ip, True)
    print("Ingress allow passed", flush=True)
    policy(name, client_owner, "client", "Egress", [])
    check(client_name, server_ip, False)
    print("Egress deny passed", flush=True)
    policy(name, client_owner, "client", "Egress", [
        {"to": [{"podSelector": selector(name, "server")}], "ports": [{"port": 8080}]}
    ])
    check(client_name, server_ip, True)
    print(f"Egress allow passed. Canary label {LABEL}={name} expires with its jobs.", flush=True)


if __name__ == "__main__":
    main()
