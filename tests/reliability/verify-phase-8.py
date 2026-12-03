"""Verify the isolated Phase 8 services through HTTP, PostgreSQL, and RabbitMQ."""

import argparse
from contextlib import ExitStack, contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
import uuid


def load_http_checks():
    spec = importlib.util.spec_from_file_location("existing_http_checks", Path(__file__).with_name("verify-phase-6.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.COMPOSE = [
        "docker", "compose", "-p", "connectbridge-phase8", "--env-file", "deployment/docker/.env.phase8",
        "-f", "deployment/docker/compose.yaml", "-f", "deployment/docker/compose.phase8.yaml",
    ]
    return module


http = load_http_checks()


def wait_for(label, predicate, seconds=60):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        result = predicate()
        if result:
            return result
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for {label}")


def submit():
    key = uuid.uuid4().hex
    correlation = "phase8-" + key
    status, headers, body = http.submit(http.order(), key, correlation)
    assert status == 202 and body["status"] == "PENDING_BILLING", (status, body)
    assert headers["X-Correlation-ID"] == correlation and body["correlationId"] == correlation
    order_id = body["orderId"]
    assert order_id.startswith("ORD-") and str(uuid.UUID(order_id[4:])) == order_id[4:]
    return order_id, correlation, key


def order_with_state(order_id, state):
    status, _, body = http.request("middleware", f"/api/v1/orders/{order_id}")
    return body if status == 200 and body["status"] == state else None


def completed(order_id, correlation):
    order = wait_for("completed order", lambda: order_with_state(order_id, "COMPLETED"))
    assert order["correlationId"] == correlation
    assert str(order["totalAmount"]) == "24.70"
    invoice = order["invoiceId"]
    assert invoice.startswith("INV-")
    status, _, body = http.request("billing", f"/api/v1/invoices/{invoice}")
    assert status == 200 and body["orderId"] == order_id
    assert http.database_value("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "1"
    for service in ("billing", "middleware"):
        assert wait_for(f"{service} publisher marking confirmation", lambda: http.database_value(
            service, f"SELECT count(*) FROM outbox_events WHERE payload->>'orderId'='{order_id}' "
                     "AND publication_status='PUBLISHED'") == "1")
    print("Completed order, one durable invoice, two confirmed outbox records, and original correlation", flush=True)
    return invoice


def rabbit_queues():
    output = http.compose("exec", "-T", "rabbit", "rabbitmqctl", "-q", "list_queues", "-p", "/connectbridge",
                          "name", "messages_ready", "--formatter", "json", capture_output=True, text=True).stdout
    return {queue["name"]: queue["messages_ready"] for queue in json.loads(output)}


def confirmed_retry(correlation):
    logs = http.compose("logs", "--no-color", "--no-log-prefix", "billing",
                        capture_output=True, text=True).stdout
    for line in logs.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if (record.get("correlationId") == correlation and record.get("message") == "Retry transfer"
                and record.get("outcome") == "CONFIRMED" and record.get("attempt") == 0):
            return True
    return False


def order_event(order_id):
    event = http.database_value("middleware",
                                f"SELECT event_id FROM outbox_events WHERE aggregate_id='{order_id}'")
    return str(uuid.UUID(event))


@contextmanager
def reject_invoice_transaction():
    http.database_value("billing", """
        CREATE FUNCTION phase8_test_transient_failure() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Isolated Phase 8 failure fixture' USING ERRCODE='40001'; END $$;
        CREATE TRIGGER phase8_test_transient BEFORE INSERT ON invoices FOR EACH ROW
            EXECUTE FUNCTION phase8_test_transient_failure();
        """)
    try:
        yield
    finally:
        http.database_value("billing", """
            DROP TRIGGER phase8_test_transient ON invoices;
            DROP FUNCTION phase8_test_transient_failure();
            """)


def operator(*arguments):
    return subprocess.run(["bash", "messaging/rabbitmq/replay", *arguments],
                          capture_output=True, text=True, timeout=15)


def container_cases():
    ids = http.compose("ps", "-q", capture_output=True, text=True).stdout.splitlines()
    subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}}", *ids], check=True)

    http.compose("stop", "rabbit")
    try:
        order, correlation, key = submit()
        assert order_with_state(order, "PENDING_BILLING")
        assert http.database_value("middleware", f"SELECT publication_status FROM outbox_events "
                                                f"WHERE aggregate_id='{order}'") == "PENDING"
        assert wait_for("publication failure retained", lambda: http.database_value(
            "middleware", f"SELECT last_error_code FROM outbox_events WHERE aggregate_id='{order}'") in
            ("UNCERTAIN", "NEGATIVE_CONFIRM"))
        assert http.submit(http.order(), key)[2]["orderId"] == order
    finally:
        http.compose("up", "-d", "--wait", "rabbit")
    invoice = completed(order, correlation)
    print("Durable order accepted during broker downtime and delivered after broker restart", flush=True)

    stable_event = order_event(order)
    previous_attempts = int(http.database_value("middleware", f"SELECT attempt_count FROM outbox_events "
                                               f"WHERE event_id='{stable_event}'"))
    http.database_value("middleware", f"""
        UPDATE outbox_events SET publication_status='PENDING', published_at=NULL,
          lease_token=gen_random_uuid(), lease_until=clock_timestamp()-interval '1 second',
          next_attempt_at=clock_timestamp()
        WHERE event_id='{stable_event}';
        """)
    wait_for("fenced lease republished after simulated confirmation-state interruption", lambda: http.database_value(
        "middleware", f"SELECT count(*) FROM outbox_events WHERE event_id='{stable_event}' "
                      f"AND attempt_count>{previous_attempts} AND publication_status='PUBLISHED'") == "1")
    assert completed(order, correlation) == invoice
    assert http.database_value("billing", f"SELECT count(*) FROM processed_messages "
                                          f"WHERE event_id='{stable_event}'") == "1"
    print("Expired publication lease recovered with the same event ID and no duplicate invoice", flush=True)

    http.compose("stop", "billing")
    try:
        durable_order, durable_correlation, _ = submit()
        wait_for("broker accepted queued request", lambda: rabbit_queues().get("billing.requests", 0) > 0)
        http.compose("restart", "rabbit")
        http.compose("up", "-d", "--wait", "rabbit")
        assert rabbit_queues().get("billing.requests", 0) > 0
    finally:
        http.compose("up", "-d", "--wait", "--no-build", "billing")
    completed(durable_order, durable_correlation)
    print("Confirmed persistent RabbitMQ request survived broker restart while Billing was stopped", flush=True)

    http.compose("restart", "billing", "middleware")
    http.eventually_health("billing")
    http.eventually_health("middleware")
    assert completed(order, correlation) == invoice
    print("Order and invoice survived application restarts", flush=True)

    with reject_invoice_transaction():
        order, correlation, _ = submit()
        wait_for("confirmed first retry transfer", lambda: confirmed_retry(correlation), 60)
        event = order_event(order)
        assert http.database_value("billing", f"SELECT count(*) FROM processed_messages WHERE event_id='{event}'") == "0"
        http.compose("stop", "rabbit")
    http.compose("up", "-d", "--wait", "rabbit")
    completed(order, correlation)
    print("Transient database failure rolled back, and the queued retry survived broker stop and restart", flush=True)

    assert rabbit_queues().get("billing.requests.dlq", 0) == 0, "Use an isolated Phase 8 test broker"
    with reject_invoice_transaction():
        order, correlation, _ = submit()
        event = order_event(order)
        wait_for("dead-letter after retry exhaustion", lambda: rabbit_queues().get("billing.requests.dlq", 0) == 1)
        assert order_with_state(order, "PENDING_BILLING")
        assert http.database_value("billing", f"SELECT count(*) FROM processed_messages WHERE event_id='{event}'") == "0"
    inspected = operator("inspect", "requests")
    assert inspected.returncode == 0 and event in inspected.stdout, (inspected.stdout, inspected.stderr)
    http.compose("stop", "rabbit")
    try:
        unavailable = operator("replay", "requests", event, "Controlled broker outage during replay")
        assert unavailable.returncode == 1
    finally:
        http.compose("up", "-d", "--wait", "rabbit")
    assert rabbit_queues().get("billing.requests.dlq", 0) == 1
    failed = operator("replay", "requests", str(uuid.uuid4()), "Controlled wrong head check")
    assert failed.returncode == 2
    assert rabbit_queues().get("billing.requests.dlq", 0) == 1
    replayed = operator("replay", "requests", event, "Transient database fixture removed")
    assert replayed.returncode == 0 and event in replayed.stdout, (replayed.stdout, replayed.stderr)
    completed(order, correlation)
    assert operator("replay", "requests", event, "Verify duplicate command is rejected").returncode == 2
    assert rabbit_queues().get("billing.requests.dlq", 0) == 0
    evidence = [json.loads(line) for line in Path("data/phase8-rabbit/replay-audit.ndjson").read_text().splitlines()]
    outcomes = {item["outcome"] for item in evidence if item["eventId"] == event}
    assert {"STARTED", "CONFIRMED", "ACK_SENT", "EMPTY", "INTERRUPTED_OR_UNCERTAIN"} <= outcomes
    print("Retry exhaustion, retained wrong-head replay, confirmed replay, and durable local audit passed", flush=True)

    try:
        http.compose("up", "-d", "--wait", "--no-build", "billing",
                     env={**os.environ, "CB_BILLING_REJECT_CUSTOMER": "CUST-001"})
        order, correlation, _ = submit()
        failed = wait_for("terminal rejected order", lambda: order_with_state(order, "FAILED"))
        assert failed["correlationId"] == correlation and failed["invoiceId"] is None
        assert http.database_value("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order}'") == "0"
        assert wait_for("confirmed BillingFailed", lambda: http.database_value("billing",
            f"SELECT publication_status FROM outbox_events WHERE aggregate_id='{order}' "
            "AND event_type='BillingFailed'") == "PUBLISHED")
        print("Explicit terminal BillingFailed policy produced FAILED without an invoice", flush=True)
    finally:
        http.compose("up", "-d", "--wait", "--no-build", "billing")


def database_outage_case():
    order, correlation, _ = submit()
    invoice = completed(order, correlation)
    http.compose("stop", "db")
    try:
        assert http.eventually_health("middleware", http.READINESS, 503)["status"] == "DOWN"
        assert http.eventually_health("middleware", http.LIVENESS)["status"] == "UP"
        http.problem(http.request("middleware", f"/api/v1/orders/{order}"), 503, "DEPENDENCY_UNAVAILABLE")
    finally:
        http.compose("up", "-d", "--wait", "db")
    http.eventually_health("middleware")
    http.eventually_health("billing")
    assert completed(order, correlation) == invoice
    print("PostgreSQL outage degraded readiness and recovered the same order and invoice", flush=True)


def jar_cases():
    os.environ["CB_MESSAGING_ENABLED"] = "true"
    http.JAR_LOGS = Path("logs/phase-8-jars")
    http.JAR_LOGS.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        for service in http.SERVICES:
            process, path = http.launch_jar(service, "phase8")
            stack.callback(http.stop_jar, process, path)
            http.eventually_health(service)
        order, correlation, _ = submit()
        completed(order, correlation)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("mode", choices=("jars", "containers", "database"))
    mode = cli.parse_args().mode
    if mode == "jars":
        jar_cases()
    elif mode == "containers":
        container_cases()
    else:
        database_outage_case()
