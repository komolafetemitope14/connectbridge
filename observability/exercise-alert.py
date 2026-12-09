#!/usr/bin/env python3
"""Exercise scrape alerting by temporarily pausing the business PostgreSQL exporter."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import signal
import subprocess
import time

import yaml

from configure import KUBE, ROOT, kubectl

NAMESPACE = "connectbridge-metrics"
DEPLOYMENT = "postgresql-exporter"
TARGET = "postgresql"
ALERT = "ScrapeTargetUnavailable"
metrics = runpy.run_path(str(Path(__file__).with_name("verify-metrics.py")))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def deployment():
    return json.loads(kubectl(NAMESPACE, "get", f"deployment/{DEPLOYMENT}", "-o", "json"))


def release_revision():
    args = ["helm", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"), "--kube-context",
            "kind-connectbridge", "-n", NAMESPACE, "list", "--filter", f"^{NAMESPACE}$", "-o", "json"]
    release, = json.loads(subprocess.check_output(args, text=True, timeout=20))
    require(release["status"] == "deployed", "Metrics release is not deployed")
    return release["revision"]


def verified_rules():
    expected, = yaml.safe_load(
        (ROOT / "deployment/helm/connectbridge-metrics/files/alerts.yaml").read_text())["groups"]
    group, = metrics["request"]("/api/v1/rules", type="alert")["groups"]
    require(group["name"] == expected["name"] and group["file"] == "/etc/connectbridge/alerts.yaml"
            and group["interval"] == 30, "Unexpected live rule group configuration")
    rules = {rule["name"]: rule for rule in group["rules"]}
    require(set(rules) == {rule["alert"] for rule in expected["rules"]}, "Unexpected live rule inventory")
    for rule in expected["rules"]:
        live = rules[rule["alert"]]
        require(live["labels"] == rule["labels"] and live["annotations"] == rule["annotations"]
                and live["duration"] == int(rule["for"].removesuffix("m")) * 60
                and live["health"] == "ok" and not live.get("lastError"),
                f"Invalid or unhealthy live rule {live['name']}")
    flags = metrics["request"]("/api/v1/status/flags")
    require(all(flags[key] == "false" for key in (
        "web.enable-lifecycle", "web.enable-admin-api", "web.enable-remote-write-receiver")),
        "A protected Prometheus endpoint is enabled")
    alertmanagers = metrics["request"]("/api/v1/alertmanagers")
    require(not any(alertmanagers.values()), "Detected an alert notification endpoint")
    return dict(group=group["name"], interval=group["interval"], rules=sorted(rules))


def current_alert():
    alerts = metrics["request"]("/api/v1/alerts")["alerts"]
    require(all(row["labels"]["alertname"] == ALERT and row["labels"].get("job") == TARGET for row in alerts),
            "An unrelated alert is active")
    require(len(alerts) <= 1, "Duplicate incident alert")
    return alerts[0] if alerts else None


def live_up():
    rows = metrics["query"]("up")
    return {row["metric"]["job"]: float(row["value"][1]) for row in rows}


def postgres_up():
    return {row["metric"]["job"]: float(row["value"][1]) for row in metrics["query"](
        'pg_up{job=~"postgresql|identity-db"}')}


def record(stream, event, **details):
    timestamp = datetime.now(timezone.utc).isoformat()
    stream.write(json.dumps(dict(event=event, time=timestamp, **details)) + "\n")
    stream.flush()
    print(f"{timestamp} {event}", flush=True)


def restore(replicas, stream):
    for attempt in range(2):
        try:
            if deployment()["spec"]["replicas"] != replicas:
                kubectl(NAMESPACE, "scale", f"deployment/{DEPLOYMENT}", "--replicas", str(replicas))
            break
        except (subprocess.SubprocessError, OSError):
            if attempt:
                raise
            time.sleep(2)
    record(stream, "replicas-restored", replicas=replicas)
    subprocess.run([*KUBE, "-n", NAMESPACE, "rollout", "status", f"deployment/{DEPLOYMENT}", "--timeout=75s"],
                   timeout=85, check=True, stdout=subprocess.DEVNULL)


def observe_outage(stream, healthy):
    missing, pending = False, False
    end = time.monotonic() + 135
    while time.monotonic() < end:
        observed = live_up()
        require(all(observed.get(job) == 1 for job in healthy - {TARGET}), "An unaffected scrape job became unhealthy")
        if observed.get(TARGET) != 1 and not missing:
            record(stream, "scrape-failure-observed", up=observed.get(TARGET))
            missing = True
        alert = current_alert()
        if alert and alert["state"] == "pending" and not pending:
            require(missing, "Alert pending before the exporter scrape was observed down")
            record(stream, "alert-pending", active_at=alert["activeAt"])
            pending = True
        if alert and alert["state"] == "firing":
            require(missing and pending, "Incomplete pending-to-firing evidence")
            record(stream, "alert-firing", active_at=alert["activeAt"], unaffected_jobs=sorted(healthy - {TARGET}))
            return
        time.sleep(3)
    raise RuntimeError("Expected alert did not reach firing within the exercise window")


def observe_recovery(stream, healthy):
    recovered, resolved = False, False
    end = time.monotonic() + 95
    while time.monotonic() < end:
        if not recovered and live_up() == dict.fromkeys(healthy, 1) and postgres_up() == {"postgresql": 1, "identity-db": 1}:
            record(stream, "scrape-and-database-recovered")
            recovered = True
        if not resolved and current_alert() is None:
            record(stream, "alert-resolved")
            resolved = True
        if recovered and resolved:
            return
        time.sleep(3)
    raise RuntimeError("Healthy scrapes and alert resolution were not both observed within the recovery window")


def interrupted(signum, frame):
    raise KeyboardInterrupt(f"Interrupted by signal {signum}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupted)
    node = kubectl(NAMESPACE, "get", "nodes", "-o", "name").strip()
    require(node == "node/connectbridge-control-plane", "Expected the dedicated Kind node")
    original = deployment()
    replicas = original["spec"]["replicas"]
    require(replicas == 1 and original["status"].get("readyReplicas") == replicas,
            "Expected one ready exporter before the exercise")
    revision = release_revision()
    forward = runpy.run_path(str(ROOT / "deployment/helm/verify-runtime.py"))["forward"]
    healthy = metrics["TARGETS"]
    with args.output.open("x") as stream, forward("metrics", "prometheus", 19090, 9090):
        require(live_up() == dict.fromkeys(healthy, 1) and postgres_up() == {"postgresql": 1, "identity-db": 1}
                and current_alert() is None, "Expected a healthy baseline with no active alerts")
        record(stream, "baseline-verified", replicas=replicas, helm_revision=revision, **verified_rules(),
               recovery=f"kubectl -n {NAMESPACE} scale deployment/{DEPLOYMENT} --replicas={replicas}")
        try:
            record(stream, "incident-started")
            kubectl(NAMESPACE, "scale", f"deployment/{DEPLOYMENT}", "--current-replicas", str(replicas), "--replicas", "0")
            observe_outage(stream, healthy)
        finally:
            # A second stop request must not interrupt the bounded recovery.
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            restore(replicas, stream)
        observe_recovery(stream, healthy)
        restored = deployment()
        require(restored["spec"] == original["spec"] and release_revision() == revision,
                "The deployment spec or Helm revision drifted during the exercise")
        record(stream, "original-state-verified", replicas=replicas, helm_revision=revision, **verified_rules())


if __name__ == "__main__":
    main()
