#!/usr/bin/env python3
"""Check that accepted orders recover across real broker and database failures."""
import json
from pathlib import Path
import runpy
import secrets
import uuid

from provision import PRIVATE
from verify import ISSUER, fetch_json, pkce_token


def main():
    reliability = runpy.run_path(str(Path(__file__).with_name("verify-container-replay.py")))
    api = reliability["api"]
    compose, sql, wait = [reliability[name] for name in ("compose", "sql", "wait_for")]
    request, status = api["request"], api["status"]
    data = json.loads((PRIVATE / "test-identities.json").read_text())["users"]
    discovery = fetch_json(ISSUER + "/.well-known/openid-configuration")
    token = pkce_token(discovery, "order-user", data["order-user"])
    orders = api["ORDERS"] + "/api/v1/orders"
    payload = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    headers = {"Idempotency-Key": secrets.token_hex(16)}

    prefix, signature = token.rsplit(".", 1)
    tampered = prefix + "." + ("B" if signature.startswith("A") else "A") + signature[1:]
    for invalid in (tampered, "malformed"):
        status(401, orders, invalid, payload, headers)

    compose("stop", "rabbit")
    try:
        accepted = status(202, orders, token, payload, headers)
        order = "ORD-" + str(uuid.UUID(accepted["orderId"].removeprefix("ORD-")))
        order_url = orders + "/" + order
        assert status(200, order_url, token)["status"] == "PENDING_BILLING"
        assert sql("middleware", f"SELECT publication_status FROM outbox_events WHERE aggregate_id='{order}'") == "PENDING"
        assert status(202, orders, token, payload, headers)["orderId"] == order
    finally:
        compose("up", "-d", "--wait", "rabbit")
    wait(lambda: status(200, order_url, token)["status"] == "COMPLETED")
    event = str(uuid.UUID(sql("middleware", f"SELECT event_id FROM outbox_events WHERE aggregate_id='{order}'")))
    wait(lambda: sql("middleware", f"SELECT publication_status FROM outbox_events WHERE event_id='{event}'")
         == "PUBLISHED")
    attempts = int(sql("middleware", f"SELECT attempt_count FROM outbox_events WHERE event_id='{event}'"))
    sql("middleware", f"""
        UPDATE outbox_events SET publication_status='PENDING', published_at=NULL,
          lease_token=gen_random_uuid(), lease_until=clock_timestamp()-interval '1 second',
          next_attempt_at=clock_timestamp()
        WHERE event_id='{event}'
        """)
    wait(lambda: sql("middleware", f"SELECT count(*) FROM outbox_events WHERE event_id='{event}' "
                     f"AND attempt_count>{attempts} AND publication_status='PUBLISHED'") == "1")
    def request_queue_drained():
        queues = json.loads(compose("exec", "-T", "rabbit", "rabbitmqctl", "-q", "list_queues", "-p",
                                    "/connectbridge", "name", "messages", "--formatter", "json"))
        return next(item["messages"] for item in queues if item["name"] == "billing.requests") == 0

    wait(request_queue_drained)
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order}'") == "1"
    assert sql("billing", f"SELECT count(*) FROM processed_messages WHERE event_id='{event}'") == "1"
    print("PASS tampered JWT rejection, asynchronous outbox recovery, stable-event re-publication, and one durable invoice")

    compose("stop", "db")
    try:
        status(200, api["ORDERS"] + "/actuator/health/liveness")
        wait(lambda: request(api["ORDERS"] + "/actuator/health/readiness")[0] == 503)
    finally:
        compose("up", "-d", "--wait", "db")
    wait(lambda: request(api["ORDERS"] + "/actuator/health/readiness")[0] == 200)
    assert status(200, order_url, token)["status"] == "COMPLETED"
    assert sql("billing", f"SELECT count(*) FROM invoices WHERE order_id='{order}'") == "1"
    print("PASS independent liveness and preserved order and invoice after PostgreSQL restart")


if __name__ == "__main__":
    main()
