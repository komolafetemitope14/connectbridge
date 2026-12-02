"""Verify the four packaged applications sequentially from the repository root."""

import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
import uuid
from datetime import datetime, timedelta

SERVICES = {"crm": 8081, "inventory": 8082, "billing": 8083, "middleware": 8084}
HEADER = "X-Correlation-ID"
HEALTH_PATHS = ("/actuator/health", "/actuator/health/liveness", "/actuator/health/readiness")
OUTPUT = Path("services/target/phase-6.4-runtime")


def request(host, port, path, *ids):
    connection = http.client.HTTPConnection(host, port, timeout=3)
    try:
        connection.putrequest("GET", path)
        for value in ids:
            connection.putheader(HEADER, value)
        connection.endheaders()
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def startup_port(process, path):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Application exited during startup. See {path}")
        match = re.search(r"Tomcat started on port (\d+)", path.read_text())
        if match:
            return int(match.group(1))
        time.sleep(0.1)
    raise TimeoutError(f"Application did not start. See {path}")


def await_health(process, host, port, path):
    deadline = time.monotonic() + 15
    last = None
    while time.monotonic() < deadline and process.poll() is None:
        last = request(host, port, HEALTH_PATHS[0])
        if last[0] == 200:
            return
        if last[0] != 503:
            break
        time.sleep(0.1)
    raise AssertionError(f"Application did not become healthy. See {path}. Last response: {last}")


def check_http(host, port, verify_errors):
    for path in HEALTH_PATHS:
        status, headers, raw = request(host, port, path)
        body = json.loads(raw)
        assert status == 200 and body["status"] == "UP", (path, status, raw)
        if path == HEALTH_PATHS[0]:
            assert set(body) == {"status", "groups"} and set(body["groups"]) == {"liveness", "readiness"}
        else:
            assert set(body) == {"status"}
        assert uuid.UUID(headers[HEADER]).version == 4
    status, _, _ = request(host, port, "/actuator/env")
    assert status == 404

    if not verify_errors:
        return

    valid = "phase-6.4_smoke"
    status, headers, _ = request(host, port, HEALTH_PATHS[0], valid)
    assert status == 200 and headers.get_all(HEADER) == [valid]

    for ids in (("invalid/smoke",), ("duplicate-first", "duplicate-second"),
                ("duplicate-same", "duplicate-same"), ("combined-first,combined-second",)):
        status, headers, raw = request(host, port, HEALTH_PATHS[0], *ids)
        assert status == 400 and headers.get_content_type() == "application/problem+json"
        generated, = headers.get_all(HEADER)
        assert uuid.UUID(generated).version == 4
        problem = json.loads(raw)
        assert problem["errorCode"] == "VALIDATION_ERROR" and problem["status"] == 400
        assert problem["correlationId"] == generated and problem["instance"] == HEALTH_PATHS[0]
        assert all(value.encode() not in raw for value in ids)

    status, headers, raw = request(host, port, "/missing?token=synthetic-sensitive-marker", valid)
    assert status == 404 and headers.get_content_type() == "application/problem+json"
    problem = json.loads(raw)
    assert problem["errorCode"] == "RESOURCE_NOT_FOUND" and problem["status"] == 404
    assert problem["instance"] == "/missing" and problem["correlationId"] == headers[HEADER] == valid
    assert b"synthetic-sensitive-marker" not in raw


def check_logs(entries, service_name, debug):
    for entry in entries:
        timestamp = entry["timestamp"]
        assert timestamp.endswith("Z") and datetime.fromisoformat(timestamp).utcoffset() == timedelta(0)
        assert entry["service"] == service_name
        assert entry["level"] and isinstance(entry["message"], str) and "@timestamp" not in entry

    messages = [entry["message"] for entry in entries]
    assert any("Commencing graceful shutdown" in message for message in messages)
    assert any("Graceful shutdown complete" in message for message in messages)
    correlated = [entry for entry in entries if entry["message"] == "Processing HTTP request"]
    if debug:
        assert any(entry.get("correlationId") == "phase-6.4_smoke" for entry in correlated)
        rejected = [entry for entry in entries if entry["message"] == "Rejected invalid correlation identifier"]
        assert len(rejected) == 4
        assert all(uuid.UUID(entry["correlationId"]).version == 4 for entry in rejected)
        assert all(entry["errorCode"] == "VALIDATION_ERROR" for entry in rejected)
        assert not any(
            marker in json.dumps(entries)
            for marker in ("invalid/smoke", "duplicate-first", "duplicate-second",
                           "duplicate-same", "combined-first", "combined-second", "synthetic-sensitive-marker")
        )
    else:
        assert not correlated
    assert all("correlationId" not in entry for entry in entries if "shutdown" in entry["message"].lower())


def verify(service, default_port, override):
    java = Path(os.environ.get("JAVA_HOME", "/usr/lib/jvm/java-21-openjdk-amd64")) / "bin/java"
    jar = Path(f"services/{service}/target/connectbridge-{service}-0.1.0-SNAPSHOT.jar")
    env = os.environ.copy()
    for key in ("SERVER_PORT", "SERVER_ADDRESS", "LOG_LEVEL", "SPRING_APPLICATION_NAME"):
        env.pop(key, None)
    env["TZ"] = "Africa/Lagos"
    host = "127.0.0.1"
    service_name = f"connectbridge-{service}"
    mode = "default"
    if override:
        mode = "override"
        host = "127.0.0.2"
        service_name += "-smoke"
        env.update(SERVER_PORT="0", SERVER_ADDRESS=host, LOG_LEVEL="DEBUG",
                   SPRING_APPLICATION_NAME=service_name)
    path = OUTPUT / f"{service}-{mode}.log"
    with path.open("w") as log:
        process = subprocess.Popen([java, "-Xmx256m", "-jar", jar], env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            port = startup_port(process, path)
            if not override:
                assert port == default_port
            await_health(process, host, port, path)
            check_http(host, port, override)
            if override:
                try:
                    request("127.0.0.1", port, HEALTH_PATHS[0])
                except ConnectionRefusedError:
                    pass
                else:
                    raise AssertionError("Override listener also accepted connections on 127.0.0.1")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise
    assert process.returncode in (-signal.SIGTERM, 128 + signal.SIGTERM)
    check_logs(records(path), service_name, override)
    print(f"{service} {mode} passed on {host}:{port}", flush=True)


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for service, default_port in SERVICES.items():
        verify(service, default_port, override=False)
        verify(service, default_port, override=True)
