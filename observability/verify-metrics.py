#!/usr/bin/env python3
"""Verify private in-cluster scraping and bounded Prometheus storage."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4

from configure import ROOT, KUBE, kubectl

# The Helm runtime verifier imports Keycloak's verify.py in this process.
wait_until = runpy.run_path(str(Path(__file__).with_name("verify.py")))["wait_until"]

NAMESPACE = "connectbridge-metrics"
BASE_URL = "http://127.0.0.1:19090"
APPS = ("crm", "inventory", "billing", "middleware")
TARGETS = {"prometheus", *APPS, "keycloak", "kong", "rabbitmq", "postgresql", "identity-db"}
IDENTIFIERS = {"correlation", "correlationid", "customerid", "orderid", "transactionid", "invoiceid"}


def request(path, **params):
    uri = BASE_URL + path
    if params:
        uri += "?" + urlencode(params)
    with urlopen(uri, timeout=6) as response:
        data = response.read()
    if not path.startswith("/api/"):
        return data.decode().strip()
    document = json.loads(data)
    if document["status"] != "success":
        raise ValueError(f"Prometheus returned a failed response for {path}")
    return document["data"]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait_targets():
    started = time.monotonic()
    while time.monotonic() - started < 125:
        items = request("/api/v1/targets", state="active")["activeTargets"]
        if len(items) == len(TARGETS) and {row["labels"]["job"] for row in items if row["health"] == "up"} == TARGETS:
            return [{"job": row["labels"]["job"], "health": row["health"], "lastScrape": row["lastScrape"]}
                    for row in items]
        time.sleep(5)
    raise RuntimeError("Prometheus scrape targets not healthy: " + json.dumps(
        [{"job": row["labels"]["job"], "health": row["health"], "error": row["lastError"]} for row in items]))


def query(expression, **params):
    return request("/api/v1/query", query=expression, **params)["result"]


def summarize():
    require("Ready" in request("/-/ready") and "Healthy" in request("/-/healthy"), "Prometheus probe failed")
    targets = wait_targets()
    expected = {
        "prometheus": ["prometheus_build_info", "prometheus_tsdb_head_series"],
        **{app: ["jvm_memory_used_bytes", "http_server_requests_seconds_count",
                 "http_server_requests_seconds_bucket"] for app in APPS},
        "keycloak": ["jvm_memory_used_bytes"],
        "kong": ["kong_http_requests_total", "kong_request_latency_ms_count"],
        "rabbitmq": ["rabbitmq_detailed_queue_messages_ready", "rabbitmq_detailed_queue_consumers"],
        "postgresql": ["pg_up", "pg_stat_database_numbackends"],
        "identity-db": ["pg_up", "pg_stat_database_numbackends"],
    }
    expected["middleware"] += [
        "connectbridge_dependency_retry_attempts_total",
        "connectbridge_dependency_retry_exhausted_total",
    ]
    samples = {}
    for job, metrics in expected.items():
        for metric in metrics:
            values = query(f'{metric}{{job="{job}"}}')
            require(values, f"Missing {metric} samples from {job}")
            if metric == "pg_up":
                require(len(values) == 1 and float(values[0]["value"][1]) == 1,
                        f"Authenticated PostgreSQL queries failed for {job}")
            timestamp, value = values[0]["value"]
            samples.setdefault(job, {})[metric] = dict(series=len(values), sample=value, timestamp=timestamp)

    camel = query('{job="middleware",__name__=~"camel_.*",routeId="order-enrichment"}')
    require(camel, "Missing Camel order-enrichment metrics")
    families = {}
    for row in camel:
        timestamp, value = row["value"]
        families.setdefault(row["metric"]["__name__"], dict(sample=value, timestamp=timestamp))
    samples["middleware"]["camel_metric_families"] = families
    cardinality = {row["metric"]["job"]: int(float(row["value"][1]))
                   for row in query('count by (job) ({job!=""})')}
    require(set(cardinality) == TARGETS and all(0 < count < 5000 for count in cardinality.values()),
            f"Unexpected scrape cardinality {cardinality}")
    labels = request("/api/v1/labels")
    require(not {label.lower().replace("_", "") for label in labels} & IDENTIFIERS,
            "Unexpected identifier label in metrics")
    flags = request("/api/v1/status/flags")
    retention = dict(time=flags["storage.tsdb.retention.time"], size=flags["storage.tsdb.retention.size"])
    # The runtime flags normalize 48h to 2d and the legacy 1GB unit to 1GiB.
    require(retention == dict(time="2d", size="1GiB"), f"Unexpected effective retention {retention}")
    return dict(targets=targets, samples=samples, cardinality=cardinality, retention=retention)


def binding():
    claim = json.loads(kubectl(NAMESPACE, "get", "pvc", "prometheus-data", "-o", "json"))
    volume = json.loads(kubectl(NAMESPACE, "get", "pv", claim["spec"]["volumeName"], "-o", "json"))
    require(claim["status"]["phase"] == volume["status"]["phase"] == "Bound"
            and claim["metadata"]["uid"] == volume["spec"]["claimRef"]["uid"],
            "Prometheus volume binding differs from its claim")
    return [claim["metadata"]["uid"], volume["metadata"]["name"], volume["metadata"]["uid"]]


def verify_persistence(forward):
    storage = binding()
    with forward("metrics", "prometheus", 19090, 9090):
        sampled_at = int(time.time())
        sample = query('timestamp(up{job="prometheus"})', time=sampled_at)
        require(len(sample) == 1, "No historical sample to retain across restart")
    prior = kubectl(NAMESPACE, "get", "pod", "-l", "app.kubernetes.io/name=prometheus",
                    "-o", "jsonpath={.items[0].metadata.uid}").strip()
    kubectl(NAMESPACE, "rollout", "restart", "deployment/prometheus")
    kubectl(NAMESPACE, "rollout", "status", "deployment/prometheus", "--timeout=120s")
    current = kubectl(NAMESPACE, "get", "pod", "-l", "app.kubernetes.io/name=prometheus",
                      "-o", "jsonpath={.items[0].metadata.uid}").strip()
    require(current and current != prior and binding() == storage, "Prometheus Pod or storage identity unexpected")
    with forward("metrics", "prometheus", 19090, 9090):
        require(query('timestamp(up{job="prometheus"})', time=sampled_at) == sample,
                "Pre-restart Prometheus sample was lost")
        wait_targets()
    return dict(volume_binding=storage, previous_pod=prior, current_pod=current, historical_query_time=sampled_at)


def verify_network(forward):
    name = "metrics-network-" + uuid4().hex[:8]
    services = ([("app", f"{app}-metrics", 9091) for app in APPS]
                + [("gateway", "kong-metrics", 8100), ("identity", "keycloak-metrics", 9000),
                   ("messaging", "rabbitmq-metrics", 15692), ("metrics", "prometheus", 9090),
                   ("metrics", "postgresql-exporter", 9187), ("metrics", "identity-db-exporter", 9187)])
    targets = [f"{service}.connectbridge-{namespace}.svc.cluster.local:{port}"
               for namespace, service, port in services]
    probe = """
for target in "$@"; do
    host=${target%:*}
    port=${target##*:}
    timeout 5 nslookup "$host" >/dev/null
    result=0
    timeout 3 nc -w 2 "$host" "$port" -e /bin/true >/dev/null 2>&1 || result=$?
    case "$result" in 1|124|143) printf 'denied %s\n' "$target" ;; *) exit 1 ;; esac
done
"""
    job = {
        "apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name},
        "spec": {"activeDeadlineSeconds": 100, "ttlSecondsAfterFinished": 30, "backoffLimit": 0,
                 "template": {"spec": {
                     "restartPolicy": "Never", "automountServiceAccountToken": False,
                     "securityContext": {"runAsNonRoot": True, "runAsUser": 65534,
                                         "seccompProfile": {"type": "RuntimeDefault"}},
                     "containers": [{"name": "probe", "image": "docker.io/library/busybox:1.37.0",
                                     "imagePullPolicy": "Never", "command": ["sh", "-ec", probe, "_", *targets],
                                     "securityContext": {"allowPrivilegeEscalation": False,
                                                         "readOnlyRootFilesystem": True,
                                                         "capabilities": {"drop": ["ALL"]}},
                                     "resources": {"requests": {"cpu": "5m", "memory": "4Mi"},
                                                   "limits": {"cpu": "50m", "memory": "16Mi"}}}],
                 }}},
    }
    subprocess.run([*KUBE, "-n", "default", "create", "-f", "-"], input=json.dumps(job),
                   text=True, check=True, timeout=20, stdout=subprocess.DEVNULL)
    subprocess.run([*KUBE, "-n", "default", "wait", "--for=condition=complete", f"job/{name}", "--timeout=105s"],
                   check=True, timeout=110, stdout=subprocess.DEVNULL)
    checked = kubectl("default", "logs", f"job/{name}").splitlines()
    require(checked == [f"denied {target}" for target in targets], "Network isolation evidence is incomplete")
    with forward("gateway", "kong", 8088, 8000):
        try:
            with urlopen("http://127.0.0.1:8088/metrics", timeout=6) as response:
                status = response.status
        except HTTPError as error:
            status = error.code
        require(status == 404, f"Kong proxy unexpectedly exposed metrics with status {status}")

    def gone():
        return not kubectl("default", "get", "job", name, "--ignore-not-found").strip()

    wait_until(gone, 80, "canary Job expiry")
    return dict(unauthorized_services_denied=targets, gateway_metrics_response=status, canary_expired=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--persistence", action="store_true", help="restart only Prometheus and verify the same sample")
    parser.add_argument("--network", action="store_true", help="verify ingress isolation using a temporary unprivileged Job")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    forward = runpy.run_path(str(ROOT / "deployment/helm/verify-runtime.py"))["forward"]
    with forward("metrics", "prometheus", 19090, 9090):
        evidence = summarize()
    if args.persistence:
        evidence["persistence"] = verify_persistence(forward)
        print("Prometheus restart preserved the claim and pre-restart sample", flush=True)
    if args.network:
        evidence["network"] = verify_network(forward)
    evidence["verified_at"] = datetime.now(timezone.utc).isoformat()
    with args.output.open("x") as stream:
        json.dump(evidence, stream, indent=2)
        stream.write("\n")
    print(f"Verified {len(evidence['targets'])} healthy metrics targets")


if __name__ == "__main__":
    main()
