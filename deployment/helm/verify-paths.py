#!/usr/bin/env python3
"""Check the deployed network policy graph against Service and Pod addresses."""
import json
from pathlib import Path
import subprocess
from uuid import uuid4

import yaml

ROOT = Path(__file__).resolve().parents[2]
KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge"]
CHART = Path(__file__).resolve().parent / "connectbridge"
TOPOLOGY = yaml.safe_load((CHART / "files/topology.yaml").read_text())
PROFILES = {name: profile for profile, names in TOPOLOGY["profiles"].items() for name in names}


def run(profile, *args, document=None):
    reply = subprocess.run(KUBE + ["-n", f"connectbridge-{profile}", *args],
                           input=json.dumps(document) if document else None, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if reply.returncode:
        raise AssertionError(f"Kubernetes command {args[0]} failed in {profile}: {reply.stderr.strip()}")
    return reply.stdout.strip()


def endpoints(name):
    profile = PROFILES[name]
    service = json.loads(run(profile, "get", "svc", name, "-o", "json"))["spec"]
    pods = json.loads(run(profile, "get", "pods", "-l", f"app.kubernetes.io/name={name}", "-o", "json"))["items"]
    pod, = [item for item in pods if not item["metadata"].get("deletionTimestamp")]
    assert service["type"] == "ClusterIP"
    return pod["metadata"]["name"], pod["status"]["podIP"], service["clusterIP"], service["ports"][0]["port"]


def connect(source, host, port, allowed, busybox=False):
    profile, pod, container = source
    if busybox:
        script = 'timeout 3 nc -w 2 "$1" "$2" -e /bin/true; r=$?; printf "\\nprobe=%s\\n" "$r"'
    else:
        script = '''timeout 3 bash -c 'exec 3<>"/dev/tcp/$1/$2"' _ "$1" "$2"
                    r=$?; printf '\\nprobe=%s\\n' "$r"'''
    result = run(profile, "exec", pod, "-c", container, "--", "sh", "-c", script, "_", host, str(port))
    expected = {"probe=0"} if allowed else {"probe=124", "probe=143"}
    if not allowed and busybox:
        expected.add("probe=1")
    assert result.splitlines()[-1] in expected, (source, host, allowed, result)


def start_canary():
    name = "phase11b-denied-" + uuid4().hex[:8]
    run("observability", "create", "-f", "-", document={
        "apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name},
        "spec": {"activeDeadlineSeconds": 90, "ttlSecondsAfterFinished": 0, "backoffLimit": 0,
                 "template": {"spec": {"restartPolicy": "Never", "automountServiceAccountToken": False,
                                       "securityContext": {"runAsNonRoot": True, "runAsUser": 65534,
                                                           "seccompProfile": {"type": "RuntimeDefault"}},
                                       "containers": [{"name": "probe", "image": "docker.io/library/busybox:1.37.0",
                                                       "imagePullPolicy": "Never", "command": ["sleep", "85"],
                                                       "securityContext": {"allowPrivilegeEscalation": False,
                                                                           "capabilities": {"drop": ["ALL"]}},
                                                       "resources": {"requests": {"cpu": "5m", "memory": "4Mi"},
                                                                     "limits": {"cpu": "50m", "memory": "16Mi"}}}]}},
                 }},
    )
    label = "batch.kubernetes.io/job-name=" + name
    run("observability", "wait", "--for=create", "pod", "-l", label, "--timeout=15s")
    run("observability", "wait", "--for=condition=Ready", "pod", "-l", label, "--timeout=15s")
    pod = run("observability", "get", "pod", "-l", label, "-o", "jsonpath={.items[0].metadata.name}")
    return "observability", pod, "probe"


def main():
    live = {name: endpoints(name) for name in PROFILES}
    for source, targets in TOPOLOGY["destinations"].items():
        client = PROFILES[source], live[source][0], source
        for target in targets:
            _, pod_ip, _, port = live[target]
            fqdn = f"{target}.connectbridge-{PROFILES[target]}.svc.cluster.local"
            connect(client, fqdn, port, True)
            connect(client, pod_ip, port, True)
            print(f"PASS {source} -> {target} via Service DNS and Pod IP", flush=True)
    for source, target in (("crm", "rabbitmq"), ("kong", "postgresql")):
        client = PROFILES[source], live[source][0], source
        _, pod_ip, cluster_ip, port = live[target]
        connect(client, cluster_ip, port, False)
        connect(client, pod_ip, port, False)
        print(f"PASS policy denies {source} -> {target} Service IP and Pod IP", flush=True)
    client = start_canary()
    connect(client, "kube-dns.kube-system.svc.cluster.local", 53, True, busybox=True)
    for target in ("postgresql", "rabbitmq", "middleware"):
        _, pod_ip, cluster_ip, port = live[target]
        host = f"{target}.connectbridge-{PROFILES[target]}.svc.cluster.local"
        run("observability", "exec", client[1], "-c", client[2], "--", "nslookup", host)
        connect(client, cluster_ip, port, False, busybox=True)
        connect(client, pod_ip, port, False, busybox=True)
        print(f"PASS unrelated Pod denied {target} Service IP and Pod IP", flush=True)


if __name__ == "__main__":
    main()
