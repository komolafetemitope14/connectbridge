"""Exercise the real Phase 6 APIs using either executable JARs or Compose containers."""

import argparse
from contextlib import ExitStack
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid
from decimal import Decimal

SERVICES = {"crm": 8081, "inventory": 8082, "billing": 8083, "middleware": 8084}
COMPOSE = ["docker", "compose", "--env-file", "deployment/docker/.env.phase6",
           "-f", "deployment/docker/compose.yaml"]
JAR_LOGS = Path("logs/phase-6-jars")
CORRELATION = "X-Correlation-ID"
READINESS = "/actuator/health/readiness"
LIVENESS = "/actuator/health/liveness"
ORDER_PATH = "/api/v1/orders"


def request(service, path, method="GET", body=None, key=None, correlation=None):
    connection = http.client.HTTPConnection("127.0.0.1", SERVICES[service], timeout=8)
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body)
    if key is not None:
        headers["Idempotency-Key"] = key
    if correlation is not None:
        headers[CORRELATION] = correlation
    try:
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        result = json.loads(response.read(), parse_float=Decimal)
        return response.status, response.headers, result
    finally:
        connection.close()


def eventually_health(service, path=READINESS, status=200):
    deadline = time.monotonic() + 45
    last = None
    while time.monotonic() < deadline:
        try:
            last = request(service, path)
            if last[0] == status:
                return last[2]
        except OSError as ex:
            last = ex
        time.sleep(0.25)
    raise AssertionError(f"{service} {path} did not reach HTTP {status}. Last result: {last}")


def problem(result, expected_status, expected_code):
    status, headers, body = result
    assert status == expected_status and body["status"] == expected_status, (status, body)
    assert headers.get_content_type() == "application/problem+json"
    assert body["errorCode"] == expected_code and body["correlationId"] == headers[CORRELATION], body


def order(customer="CUST-001", product="PROD-002", quantity=2):
    return {"customerId": customer, "items": [{"productId": product, "quantity": quantity}]}


def submit(payload, key, correlation=None):
    return request("middleware", ORDER_PATH, "POST", payload, key, correlation)


def scenario():
    for service in SERVICES:
        assert eventually_health(service)["status"] == "UP"
        assert eventually_health(service, LIVENESS)["status"] == "UP"
        print(f"{service} liveness and readiness HTTP 200", flush=True)

    assert request("crm", "/api/v1/customers/CUST-001")[2]["status"] == "ACTIVE"
    assert request("crm", "/api/v1/customers/CUST-002")[2]["status"] == "INACTIVE"
    problem(request("crm", "/api/v1/customers/unknown"), 404, "RESOURCE_NOT_FOUND")
    assert request("inventory", "/api/v1/products/PROD-002")[2]["unitPrice"] == Decimal("12.35")
    unavailable = request("inventory", "/api/v1/inventory/check", "POST", {"items": order(quantity=3)["items"]})
    assert unavailable[0] == 200 and unavailable[2]["available"] is False
    problem(request("billing", "/api/v1/invoices/unknown"), 404, "RESOURCE_NOT_FOUND")
    problem(request("billing", "/api/v1/invoices", "POST", {}), 404, "RESOURCE_NOT_FOUND")
    invoice_id = database_value("billing", "SELECT invoice_id FROM invoices ORDER BY created_at DESC LIMIT 1")
    assert invoice_id, "Run the Maven integration suite to create a simulated invoice"
    status, _, invoice = request("billing", f"/api/v1/invoices/{invoice_id}")
    assert status == 200 and invoice["invoiceId"] == invoice_id and invoice["status"] == "ISSUED"
    problem(submit(order(customer="CUST-002"), uuid.uuid4().hex), 422, "CUSTOMER_INACTIVE")
    problem(submit(order(quantity=3), uuid.uuid4().hex), 422, "INSUFFICIENT_INVENTORY")

    key = uuid.uuid4().hex
    original = f"phase6-original-{key}"
    status, headers, accepted = submit(order(), key, original)
    assert status == 202 and headers[CORRELATION] == accepted["correlationId"] == original, accepted
    assert accepted["status"] == "PENDING_BILLING"
    location = headers["Location"]
    status, _, details = request("middleware", location)
    assert status == 200 and details["invoiceId"] is None
    assert details["totalAmount"] == Decimal("24.70") and details["status"] == "PENDING_BILLING"
    assert details["items"][0]["unitPrice"] == Decimal("12.35")
    retry = f"phase6-replay-{key}"
    status, headers, replayed = submit(order(), key, retry)
    assert status == 202 and replayed == accepted and headers["Location"] == location
    assert headers[CORRELATION] == retry
    problem(submit(order(quantity=1), key), 409, "IDEMPOTENCY_CONFLICT")
    order_id = accepted["orderId"]
    assert order_id.startswith("ORD-") and str(uuid.UUID(order_id[4:])) == order_id[4:]
    assert database_value("middleware", "SELECT publication_status FROM outbox_events "
                          f"WHERE aggregate_id = '{order_id}'") == "PENDING"
    print(f"Real-service order acceptance, authoritative pricing, replay and conflict passed for {location}", flush=True)
    return key, location, accepted


def verify_restart(key, location, accepted):
    eventually_health("middleware")
    status, _, state = request("middleware", location)
    assert status == 200 and state["status"] == "PENDING_BILLING" and state["invoiceId"] is None
    assert submit(order(), key)[2] == accepted
    print("Order and original acceptance survived Middleware restart", flush=True)


def compose(*arguments, **options):
    return subprocess.run([*COMPOSE, *arguments], check=True, **options)


def database_value(service, sql):
    completed = compose("exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
                        "-U", "connectbridge_admin", "-d", f"cb_{service}", "-c", sql,
                        capture_output=True, text=True)
    return completed.stdout.strip()


def container_scenario():
    for service in SERVICES:
        uid = compose("exec", "-T", service, "id", "-u", capture_output=True, text=True).stdout.strip()
        assert uid == "10001", (service, uid)
    key, location, accepted = scenario()
    names = compose("ps", "--format", "{{.Name}}", capture_output=True, text=True).stdout.splitlines()
    subprocess.run(["docker", "stats", "--no-stream", "--format",
                    "{{.Name}}  {{.MemUsage}}  {{.CPUPerc}}", *names], check=True)
    compose("restart", "middleware")
    verify_restart(key, location, accepted)

    compose("stop", "crm")
    try:
        problem(submit(order(), uuid.uuid4().hex), 503, "DEPENDENCY_UNAVAILABLE")
        assert submit(order(), key)[2] == accepted
        print("CRM outage returned controlled HTTP 503 and preserved idempotent replay", flush=True)
    finally:
        compose("up", "-d", "--wait", "crm")

    recovery_key = uuid.uuid4().hex
    recovery_started = time.monotonic()
    while True:
        recovery = submit(order(), recovery_key)
        if recovery[0] == 202:
            assert recovery[2]["status"] == "PENDING_BILLING"
            break
        problem(recovery, 503, "DEPENDENCY_UNAVAILABLE")
        if time.monotonic() - recovery_started >= 30:
            raise AssertionError("New orders did not recover within 30 seconds of CRM becoming healthy")
        time.sleep(0.5)
    print(f"New order acceptance recovered {time.monotonic() - recovery_started:.2f}s after CRM restart", flush=True)

    compose("stop", "db")
    try:
        assert eventually_health("middleware", READINESS, 503)["status"] == "DOWN"
        assert eventually_health("middleware", LIVENESS)["status"] == "UP"
        problem(request("middleware", location), 503, "DEPENDENCY_UNAVAILABLE")
        print("PostgreSQL outage failed readiness while liveness stayed UP", flush=True)
    finally:
        compose("up", "-d", "--wait", "db")
    for service in SERVICES:
        assert eventually_health(service)["status"] == "UP"
    assert submit(order(), key)[2] == accepted
    print("PostgreSQL restart restored readiness and preserved the order", flush=True)


def launch_jar(service, suffix):
    java = Path(os.environ.get("JAVA_HOME", "/usr/lib/jvm/java-21-openjdk-amd64")) / "bin/java"
    jar = Path(f"services/{service}/target/connectbridge-{service}-0.1.0-SNAPSHOT.jar")
    env = os.environ.copy()
    env.update(SERVER_ADDRESS="127.0.0.1", SERVER_PORT=str(SERVICES[service]), TZ="Africa/Lagos")
    path = JAR_LOGS / f"{service}-{suffix}.log"
    with path.open("w") as output:
        process = subprocess.Popen([java, "-Xmx192m", "-XX:ActiveProcessorCount=2", "-jar", jar],
                                   env=env, stdout=output, stderr=subprocess.STDOUT)
    return process, path


def stop_jar(process, path):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=25)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
    assert process.returncode in (-signal.SIGTERM, 128 + signal.SIGTERM), path
    records = [json.loads(line) for line in path.read_text().splitlines() if line]
    assert any("Graceful shutdown complete" in record["message"] for record in records)
    assert all(record["timestamp"].endswith("Z") for record in records)


def jar_scenario():
    JAR_LOGS.mkdir(parents=True, exist_ok=True)
    pids = []
    with ExitStack() as applications:
        for service in SERVICES:
            process, path = launch_jar(service, "initial")
            applications.callback(stop_jar, process, path)
            pids.append(str(process.pid))
            eventually_health(service)
        key, location, accepted = scenario()
        subprocess.run(["ps", "-o", "pid,rss,comm", "-p",
                        ",".join(pids)], check=True)
        stop_jar(process, path)
        restarted, restarted_path = launch_jar("middleware", "restart")
        applications.callback(stop_jar, restarted, restarted_path)
        verify_restart(key, location, accepted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("jars", "containers"))
    if parser.parse_args().mode == "jars":
        jar_scenario()
    else:
        container_scenario()
