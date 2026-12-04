#!/usr/bin/env python3
"""Check the gateway limits, correlation, host exposure and upstream recovery."""
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import runpy
import socket
import subprocess
import tempfile
import time
from uuid import UUID, uuid4

gateway = runpy.run_path(str(Path(__file__).with_name("verify.py")))
expect, orders = gateway["expect"], gateway["ORDERS"]
from provision import PRIVATE
from verify import ISSUER, fetch_json, pkce_token

COMPOSE = ["docker", "compose", "-p", "connectbridge-phase10a", "--env-file", "deployment/docker/.env.phase8",
           "--env-file", "deployment/docker/phase9-images.env", "-f", "deployment/docker/compose.yaml",
           "-f", "deployment/docker/compose.phase8.yaml", "-f", "deployment/docker/compose.phase9-apps.yaml",
           "-f", "deployment/docker/compose.phase10.yaml"]


def compose(*args):
    return subprocess.check_output([*COMPOSE, *args], text=True, timeout=90).strip()


def sql(statement, database="middleware"):
    return compose("exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
                   "-U", "connectbridge_admin", "-d", f"cb_{database}", "-c", statement)


def raw(method, path, headers=(), body=None, chunked=False):
    connection = HTTPConnection("127.0.0.1", 8088, timeout=10)
    try:
        connection.putrequest(method, path)
        for name, value in headers:
            connection.putheader(name, value)
        if chunked:
            connection.putheader("Transfer-Encoding", "chunked")
        elif body is not None:
            connection.putheader("Content-Length", str(len(body)))
        connection.endheaders(body, encode_chunked=chunked)
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def main():
    token = pkce_token(fetch_json(ISSUER + "/.well-known/openid-configuration"), "order-user",
                       json.loads((PRIVATE / "test-identities.json").read_text())["users"]["order-user"])
    authorization = {"Authorization": "Bearer " + token}
    payload = {"customerId": "CUST-001", "items": [{"productId": "PROD-001", "quantity": 1}]}
    key = uuid4().hex
    headers = {**authorization, "Idempotency-Key": key, "Content-Type": "application/json"}

    for port in (8081, 8082, 8083, 8084, 5678, 55432):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                raise AssertionError(f"Unexpected host listener on port {port}")
        except ConnectionRefusedError:
            pass
    for name in ("crm", "inventory", "billing", "middleware", "rabbit", "db"):
        state = subprocess.check_output(["docker", "inspect", "--format",
                                         "{{len .HostConfig.PortBindings}}", f"connectbridge-phase10a-{name}-1"],
                                        text=True).strip()
        assert state == "0"
    print("PASS host ports closed and no application, database or broker port bindings")

    correlation = "controls-" + uuid4().hex
    content = json.dumps(payload).encode()
    for value in ("invalid value", "a" * 129, "one,two"):
        status, meta, response = raw("POST", orders, [*headers.items(), ("X-Correlation-ID", value)], content)
        assert status == 400 and json.loads(response)["correlationId"] == meta["X-Correlation-ID"]
        assert meta["X-Correlation-ID"] != value
    status, meta, response = raw("POST", orders, [*headers.items(), ("X-Correlation-ID", "one"),
                                                  ("x-correlation-id", "two")], content)
    assert status == 400 and json.loads(response)["correlationId"] == meta["X-Correlation-ID"]
    meta, _ = expect(404, "GET", "/does-not-exist", {"X-Correlation-ID": correlation})
    assert meta["X-Correlation-ID"] == correlation
    for chunked in (False, True):
        big = b"x" * (64 * 1024 + 1)
        status, meta, response = raw("POST", orders, [*headers.items(), ("X-Correlation-ID", correlation)],
                                     iter((big[:32768], big[32768:])) if chunked else big, chunked)
        assert status == 413 and meta["X-Correlation-ID"] == correlation and token.encode() not in response
    status, _, response = raw("POST", orders, list(headers.items()), b"{")
    assert status == 400 and "correlationId" in json.loads(response)
    expect(400, "POST", orders, headers, {**payload, "items": []})
    expect(415, "POST", orders, {**headers, "Content-Type": "text/plain"}, payload)
    assert sql(f"SELECT count(*) FROM idempotency_records WHERE idempotency_key='{key}'") == "0"
    meta, order = expect(202, "POST", orders, headers, payload)
    assert re.fullmatch(r"[A-Za-z0-9._-]{1,128}", meta["X-Correlation-ID"])
    assert meta["X-Correlation-ID"] == order["correlationId"]
    order_id = "ORD-" + str(UUID(order["orderId"].removeprefix("ORD-")))
    generated = meta["X-Correlation-ID"]
    for service in ("middleware", "billing"):
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            if sql(f"SELECT correlation_id FROM outbox_events WHERE payload->>'orderId'='{order_id}'", service) == generated:
                break
            time.sleep(0.4)
        else:
            raise AssertionError(f"Correlation missing from {service} outbox")
    print("PASS correlation validation and generation, fixed-length and chunked 413, JSON and media validation")

    # Reusing an accepted key tests real transport responses without creating fresh orders per hit.
    limited_key = uuid4().hex
    for attempt in range(45):
        sent = {**headers, "X-Forwarded-For": f"192.0.2.{attempt + 1}", "X-Correlation-ID": correlation}
        status, meta, _ = raw("POST", orders, list(sent.items()), content)
        if status == 429:
            break
        assert status == 202
    else:
        raise AssertionError("Expected route rate limit even with changing forwarding headers")
    assert meta["X-Correlation-ID"] == correlation
    status, meta, body = raw("POST", orders, list({**sent, "Idempotency-Key": limited_key}.items()), content)
    assert status == 429 and token.encode() not in body
    assert sql(f"SELECT count(*) FROM idempotency_records WHERE idempotency_key='{limited_key}'") == "0"
    time.sleep(int(meta["Retry-After"]) + 1)
    expect(202, "POST", orders, {**headers, "Idempotency-Key": limited_key}, payload)
    print("PASS normal submissions, IP rate limit despite spoofed forwarding headers, and no rejected business effect")

    location = orders + "/" + order["orderId"]
    retrieval = orders + "/ORD-" + str(uuid4())
    reading = [*authorization.items(), ("X-Correlation-ID", correlation)]
    for _ in range(125):
        status, meta, _ = raw("GET", retrieval, reading)
        if status == 429:
            break
        assert status == 404 and meta["X-RateLimit-Limit-Minute"] == "120"
    else:
        raise AssertionError("Expected retrieval rate limit")
    assert meta["X-Correlation-ID"] == correlation
    time.sleep(int(meta["Retry-After"]) + 1)
    expect(200, "GET", location, dict(reading))
    print("PASS 120-per-minute retrieval limit and recovery")
    trace = {**authorization, "X-Correlation-ID": correlation}
    compose("stop", "middleware")
    try:
        status, meta, body = raw("GET", location, list(trace.items()))
        assert status in (502, 503, 504) and meta["X-Correlation-ID"] == correlation
        assert token.encode() not in body and b"stacktrace" not in body.lower()
    finally:
        compose("up", "-d", "--wait", "--no-build", "--pull", "never", "middleware")
    expect(200, "GET", location, trace)
    middleware = "connectbridge-phase10a-middleware-1"
    subprocess.run(["docker", "pause", middleware], check=True, stdout=subprocess.DEVNULL)
    try:
        started = time.monotonic()
        status, meta, body = raw("GET", location, list(trace.items()))
        assert status == 504 and 4.5 <= time.monotonic() - started < 8
        assert meta["X-Correlation-ID"] == correlation and token.encode() not in body
    finally:
        subprocess.run(["docker", "unpause", middleware], check=True, stdout=subprocess.DEVNULL)
    expect(200, "GET", location, trace)
    _, same = expect(202, "POST", orders, headers, payload)
    assert same["orderId"] == order["orderId"]
    assert sql(f"SELECT count(*) FROM idempotency_records WHERE idempotency_key='{key}'") == "1"
    for name in ("kong", "middleware"):
        logs = compose("logs", "--no-color", "--tail", "500", name)
        assert token not in logs
    print("PASS stopped Middleware, bounded 504, recovery, safe logs and stable idempotency")

    # A closed local port gives a deterministic TCP refusal independently of Docker DNS caching.
    with tempfile.TemporaryDirectory(prefix="connectbridge-refused-") as directory:
        fixture = Path(directory)
        source = Path(__file__).with_name("kong.yaml").read_text()
        rules = fixture / "kong.yaml"
        rules.write_text(source.replace("http://middleware:8080", "http://127.0.0.1:8999"))
        overlay = fixture / "compose.yaml"
        overlay.write_text(json.dumps({"services": {"kong": {"volumes": [
            {"type": "bind", "source": str(rules), "target": "/etc/kong/connectbridge.yaml", "read_only": True}
        ]}}}))
        up = ("up", "-d", "--no-deps", "--force-recreate", "--wait", "--no-build", "--pull", "never", "kong")
        try:
            compose("-f", str(overlay), *up)
            status, meta, problem = raw("GET", location, list(trace.items()))
            assert status == 502 and meta["X-Correlation-ID"] == correlation and token.encode() not in problem
        finally:
            compose(*up)
    expect(200, "GET", location, trace)
    assert sql(f"SELECT count(*) FROM invoices WHERE order_id='{order_id}'", "billing") == "1"
    print("PASS TCP refusal, recovery, and exactly one persisted invoice")


if __name__ == "__main__":
    main()
