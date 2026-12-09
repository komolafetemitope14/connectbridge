#!/usr/bin/env python3
"""Verify the local log path, access boundaries and optional restart persistence."""

import argparse
from datetime import datetime, timedelta
import hashlib
from http.cookiejar import CookieJar
import json
import re
import runpy
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

from configure import KUBE, NAMESPACE, ROOT, RUNTIME, kubectl

APP = "connectbridge-app"
APP_ENDPOINTS = {
    "crm": "/api/v1/customers/CUST-001",
    "inventory": "/api/v1/products/PROD-001",
    "billing": "/api/v1/invoices/INV-verification",
    "middleware": "/api/v1/orders/ORD-verification",
}
GRAFANA_URL = "http://127.0.0.1:3001"
DATASOURCE = "/api/datasources/uid/connectbridge-loki"
LOKI_PROXY = "/api/datasources/proxy/uid/connectbridge-loki/loki/api/v1"


def request(client, url, status, headers=None, data=None):
    headers = dict(headers or {})
    if data is not None:
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    try:
        reply = client.open(Request(url, data, headers), timeout=8)
    except HTTPError as error:
        reply = error
    with reply:
        assert reply.status == status, (url.split("?", 1)[0], reply.status, status)
        return json.load(reply)


def wait_until(test, limit, description):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        value = test()
        if value:
            return value
        time.sleep(1)
    raise AssertionError(f"Timed out waiting for {description}")


def rbac():
    alloy = f"system:serviceaccount:{NAMESPACE}:alloy"
    for namespace, action, resource, extra, allowed in (
        (APP, "get", "pods", [], True),
        (APP, "list", "pods", [], True),
        (APP, "watch", "pods", [], True),
        (APP, "get", "pods", ["--subresource=log"], True),
        (APP, "create", "pods", ["--subresource=exec"], False),
        (APP, "list", "secrets", [], False),
        ("connectbridge-identity", "get", "pods", ["--subresource=log"], False),
        (NAMESPACE, "get", "secrets", [], False),
        (None, "list", "pods", [], False),
    ):
        scope = ["-n", namespace] if namespace else ["--all-namespaces"]
        result = subprocess.run([*KUBE, "auth", "can-i", action, resource, *scope, *extra, "--as", alloy],
                                capture_output=True, text=True, timeout=15)
        assert (result.returncode, result.stdout.strip()) == ((0, "yes") if allowed else (1, "no")), (
            namespace, action, resource, extra)
    print("PASS Alloy RBAC allows application Pod discovery and log reads only", flush=True)


def application_logs(forward):
    client = build_opener()
    traces = {}
    start = time.time_ns() - 2_000_000_000
    for name, path in APP_ENDPOINTS.items():
        trace = "phase13-" + uuid4().hex
        with forward("app", name, 18080, 8080):
            error = request(client, "http://127.0.0.1:18080" + path, 401, {"X-Correlation-ID": trace})
            assert error["correlationId"] == trace
        traces[name] = trace
    return start, traces


def query_logs(client, fixture):
    start, traces = fixture
    for name, trace in traces.items():
        params = urlencode({
            "query": f'{{service_name="{name}",namespace="{APP}",environment="dev"}} | json | correlationId="{trace}"',
            "start": start, "end": time.time_ns(), "limit": 20,
        })
        def search():
            doc = request(client, f"{GRAFANA_URL}{LOKI_PROXY}/query_range?{params}", 200)
            assert doc["status"] == "success"
            for stream in doc["data"]["result"]:
                for timestamp, line in stream["values"]:
                    log = json.loads(line)
                    if log.get("correlationId") == trace and log.get("outcome") == "REJECTED":
                        assert log["timestamp"].endswith("Z")
                        assert int(timestamp) >= start
                        return True
            return False
        wait_until(search, 35, f"the {name} authentication log")

    series_params = urlencode({"match[]": f'{{namespace="{APP}",environment="dev"}}', "start": start, "end": time.time_ns()})
    series = request(client, f"{GRAFANA_URL}{LOKI_PROXY}/series?{series_params}", 200)["data"]
    assert {entry["service_name"] for entry in series} == set(APP_ENDPOINTS)
    assert all(set(entry) == {"service_name", "namespace", "environment"} for entry in series)
    print("PASS Grafana queried correlated JSON logs from CRM, Inventory, Billing and Middleware with bounded labels",
          flush=True)


def login():
    anonymous = build_opener()
    request(anonymous, GRAFANA_URL + DATASOURCE, 401)
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    request(client, GRAFANA_URL + "/login", 200, data={
        "user": "cb-admin", "password": (RUNTIME / "admin-password").read_text(),
    })
    assert request(client, GRAFANA_URL + "/api/user", 200)["login"] == "cb-admin"
    source = request(client, GRAFANA_URL + DATASOURCE, 200)
    assert source["type"] == "loki" and source["url"] == "http://loki:3100" and source["readOnly"]
    assert request(client, GRAFANA_URL + DATASOURCE + "/health", 200)["status"] == "OK"
    print("PASS Grafana denies anonymous datasource access and the provisioned Loki datasource is healthy", flush=True)
    return client


def historical_logs(client, before):
    end = int(before.timestamp()) * 1_000_000_000
    start = end - int(timedelta(hours=4).total_seconds()) * 1_000_000_000
    checksums = {}
    for name in APP_ENDPOINTS:
        params = urlencode({
            "query": f'{{service_name="{name}",namespace="{APP}",environment="dev"}} | json | __error__=""',
            "start": start, "end": end, "limit": 20,
        })
        doc = request(client, f"{GRAFANA_URL}{LOKI_PROXY}/query_range?{params}", 200)
        assert doc["status"] == "success"
        entries = sorted((timestamp, line) for stream in doc["data"]["result"] for timestamp, line in stream["values"])
        assert entries and all(start <= int(timestamp) < end for timestamp, _ in entries), name
        checksums[name] = hashlib.sha256(json.dumps(entries).encode()).hexdigest()
    print(f"PASS historical JSON logs before {before.isoformat()} {json.dumps(checksums, sort_keys=True)}", flush=True)


def dashboard(client, fixture):
    result = request(client, GRAFANA_URL + "/api/dashboards/uid/connectbridge-application-logs", 200)
    assert result["meta"]["provisioned"]
    panel, = result["dashboard"]["panels"]
    assert panel["type"] == "logs" and panel["datasource"]["uid"] == "connectbridge-loki"
    expression = panel["targets"][0]["expr"]
    assert "${correlation:doublequote}" in expression
    start, traces = fixture
    trace = traces["middleware"]
    params = urlencode({"query": expression.replace("${correlation:doublequote}", json.dumps(trace)),
                        "start": start, "end": time.time_ns(), "limit": 20})
    doc = request(client, f"{GRAFANA_URL}{LOKI_PROXY}/query_range?{params}", 200)
    assert doc["status"] == "success" and doc["data"]["result"]
    assert all(stream["stream"]["service_name"] == "middleware" and stream["values"]
               and all(json.loads(line)["correlationId"] == trace for _, line in stream["values"])
               for stream in doc["data"]["result"])
    print("PASS saved dashboard LogQL returned only the selected Middleware correlation ID", flush=True)


def pods(name):
    return json.loads(kubectl(NAMESPACE, "get", "pod", "-l", f"app.kubernetes.io/name={name}", "-o", "json"))["items"]


def rollout(name):
    subprocess.run([*KUBE[:-1], "-n", NAMESPACE, "rollout", "status", f"deployment/{name}", "--timeout=150s"],
                   check=True, timeout=165, stdout=subprocess.DEVNULL)


def restart(name):
    original, = pods(name)
    kubectl(NAMESPACE, "rollout", "restart", f"deployment/{name}")
    rollout(name)
    current, = pods(name)
    assert current["metadata"]["uid"] != original["metadata"]["uid"]


def persistence(forward, client, fixture):
    positions = "/var/lib/alloy/loki.source.kubernetes.application/positions.yml"
    kubectl(NAMESPACE, "exec", "deploy/alloy", "--", "test", "-s", positions)
    alloy, = pods("alloy")
    kubectl(NAMESPACE, "scale", "deployment/alloy", "--replicas=0")
    try:
        wait_until(lambda: not pods("alloy"), 80, "Alloy to stop")
        restart("loki")
        with forward("observability", "grafana", 3001, 3000):
            query_logs(client, fixture)
        print("PASS Loki returned the pre-restart logs while Alloy was stopped", flush=True)
    finally:
        kubectl(NAMESPACE, "scale", "deployment/alloy", "--replicas=1")
        rollout("alloy")
    current, = pods("alloy")
    assert current["metadata"]["uid"] != alloy["metadata"]["uid"]
    kubectl(NAMESPACE, "exec", "deploy/alloy", "--", "test", "-s", positions)
    restart("grafana")
    fresh = application_logs(forward)
    with forward("observability", "grafana", 3001, 3000):
        assert request(client, GRAFANA_URL + "/api/user", 200)["login"] == "cb-admin"
        query_logs(client, fresh)
    print("PASS Alloy kept its positions file, new logs arrived after restart, and the Grafana session survived", flush=True)


def network_isolation():
    name = "phase13-network-" + uuid4().hex[:8]
    manifest = {
        "apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name},
        "spec": {"activeDeadlineSeconds": 80, "ttlSecondsAfterFinished": 0, "backoffLimit": 0,
                 "template": {"spec": {
                     "restartPolicy": "Never", "automountServiceAccountToken": False,
                     "securityContext": {"runAsNonRoot": True, "runAsUser": 65534,
                                         "seccompProfile": {"type": "RuntimeDefault"}},
                     "containers": [{"name": "probe", "image": "docker.io/library/busybox:1.37.0",
                                     "imagePullPolicy": "Never", "command": ["sleep", "70"],
                                     "securityContext": {"allowPrivilegeEscalation": False,
                                                         "readOnlyRootFilesystem": True,
                                                         "capabilities": {"drop": ["ALL"]}},
                                     "resources": {"requests": {"cpu": "5m", "memory": "4Mi"},
                                                   "limits": {"cpu": "50m", "memory": "16Mi"}}}],
                 }}},
    }
    subprocess.run([*KUBE, "-n", APP, "create", "-f", "-"], input=json.dumps(manifest), text=True,
                   check=True, timeout=20, stdout=subprocess.DEVNULL)
    label = f"batch.kubernetes.io/job-name={name}"
    def probe():
        data = json.loads(kubectl(APP, "get", "pods", "-l", label, "-o", "json"))["items"]
        return next((p["metadata"]["name"] for p in data if any(
            c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))), None)
    pod = wait_until(probe, 18, "network test Pod")
    for component, port in (("loki", 3100), ("grafana", 3000), ("alloy", 12345)):
        live, = pods(component)
        targets = [live["status"]["podIP"]]
        if component != "alloy":
            hostname = f"{component}.{NAMESPACE}.svc.cluster.local"
            kubectl(APP, "exec", pod, "--", "nslookup", hostname)
            targets += [hostname]
        for target in targets:
            result = kubectl(APP, "exec", pod, "--", "sh", "-c",
                             'timeout 3 nc -w 2 "$1" "$2" -e /bin/true >/dev/null 2>&1; printf "%s" "$?"',
                             "_", target, str(port))
            assert re.fullmatch(r"1|124|143", result), (component, target, result)
    print("PASS unrelated workload can resolve observability DNS but cannot reach Loki, Grafana or Alloy",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--persistence", action="store_true", help="restart only the observability workloads")
    parser.add_argument("--network", action="store_true", help="use a temporary unprivileged network canary")
    parser.add_argument("--historical-before", type=datetime.fromisoformat, help="check four hours of logs before this time")
    parser.add_argument("--dashboard", action="store_true", help="also verify the provisioned application dashboard")
    args = parser.parse_args()
    if args.historical_before and args.historical_before.tzinfo is None:
        parser.error("--historical-before requires a timezone offset")
    forward = runpy.run_path(str(ROOT / "deployment/helm/verify-runtime.py"))["forward"]
    rbac()
    fixture = application_logs(forward)
    with forward("observability", "grafana", 3001, 3000):
        client = login()
        query_logs(client, fixture)
        if args.historical_before:
            historical_logs(client, args.historical_before)
        if args.dashboard:
            dashboard(client, fixture)
    if args.persistence:
        persistence(forward, client, fixture)
    if args.network:
        network_isolation()


if __name__ == "__main__":
    main()
