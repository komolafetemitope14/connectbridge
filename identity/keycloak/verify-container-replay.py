#!/usr/bin/env python3
"""Verify authenticated replay against the dedicated Phase 9C broker and database."""
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import runpy
import secrets
import subprocess
import time
import uuid

from provision import PRIVATE
from verify import ISSUER, fetch_json, pkce_token

api = runpy.run_path(str(Path(__file__).with_name("verify-applications.py")))
status = api["status"]
COMPOSE = ["docker", "compose", "-p", "connectbridge-phase9c",
           "--env-file", "deployment/docker/.env.phase8", "--env-file", "deployment/docker/phase9-images.env", "-f", "deployment/docker/compose.yaml",
           "-f", "deployment/docker/compose.phase8.yaml", "-f", "deployment/docker/compose.phase9-apps.yaml"]


def compose(*args):
    return subprocess.check_output([*COMPOSE, *args], text=True, timeout=60).strip()


def sql(service, statement):
    return compose("exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
                   "-U", "connectbridge_admin", "-d", f"cb_{service}", "-c", statement)


def wait_for(check, seconds=55):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.4)
    raise AssertionError("Recovery check timed out")


def dlq_depth():
    queues = json.loads(compose("exec", "-T", "rabbit", "rabbitmqctl", "-q", "list_queues", "-p",
                                "/connectbridge", "name", "messages_ready", "--formatter", "json"))
    return next(item["messages_ready"] for item in queues if item["name"] == "billing.requests.dlq")


@contextmanager
def fail_invoice():
    sql("billing", """
        CREATE FUNCTION phase9c_retry_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Controlled Phase 9C rollback' USING ERRCODE='40001'; END $$;
        CREATE TRIGGER phase9c_retry_fixture BEFORE INSERT ON invoices FOR EACH ROW
        EXECUTE FUNCTION phase9c_retry_fixture();
    """)
    try:
        yield
    finally:
        sql("billing", "DROP TRIGGER phase9c_retry_fixture ON invoices; DROP FUNCTION phase9c_retry_fixture();")


def main():
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
    identities = json.loads((PRIVATE / "test-identities.json").read_text())["users"]
    customer, inspector, operator = [pkce_token(discovery, name, identities[name])
                                     for name in ("order-user", "inspector", "replay-operator")]
    operations = api["ORDERS"] + "/api/v1/operations/dead-letters/requests"
    orders = api["ORDERS"] + "/api/v1/orders"
    assert dlq_depth() == 0
    with fail_invoice():
        accepted = status(202, orders, customer, {"customerId": "CUST-001",
                          "items": [{"productId": "PROD-001", "quantity": 1}]},
                          {"Idempotency-Key": secrets.token_hex(16)})
        order_id = "ORD-" + str(uuid.UUID(accepted["orderId"].removeprefix("ORD-")))
        event = str(uuid.UUID(sql("middleware", f"SELECT event_id FROM outbox_events WHERE aggregate_id='{order_id}'")))
        wait_for(lambda: dlq_depth() == 1)
        assert sql("billing", f"SELECT count(*) FROM processed_messages WHERE event_id='{event}'") == "0"
        assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "0"
        assert status(200, orders + "/" + order_id, customer)["status"] == "PENDING_BILLING"
        assert status(200, operations, inspector)["eventId"] == event
        replay = {"eventId": event, "reason": "Controlled recovery after PostgreSQL rollback"}
        status(401, operations + "/replay", body=replay)
        status(403, operations + "/replay", inspector, replay)
        assert dlq_depth() == 1
    assert status(200, operations + "/replay", operator, replay)["status"] == "ACK_SENT"
    wait_for(lambda: dlq_depth() == 0)
    wait_for(lambda: status(200, orders + "/" + order_id, customer)["status"] == "COMPLETED")
    assert status(200, operations + "/replay", operator, replay)["status"] == "EMPTY"
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'") == "1"
    assert sql("billing", f"SELECT count(*) FROM processed_messages WHERE event_id='{event}'") == "1"
    claims = json.loads(base64.urlsafe_b64decode(operator.split(".")[1] + "=="))
    audit = [json.loads(line) for line in compose("exec", "-T", "middleware", "cat",
                                                 "/var/lib/connectbridge/audit/replay.ndjson").splitlines()]
    outcomes = {row["outcome"] for row in audit if row["eventId"] == event
                and row["operator"] == ISSUER + "|" + claims["sub"] and row["action"] == "REPLAY"}
    assert {"STARTED", "CONFIRMED", "ACK_SENT", "EMPTY"} <= outcomes
    print("PASS real PostgreSQL rollback, DLQ retry exhaustion, authorized confirmation and acknowledgement, and one invoice")


if __name__ == "__main__":
    main()
