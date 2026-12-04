"""Generate the local Phase 8 credentials and definition file outside Git."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets

def build_definitions(values, retry_base_ms):
    vhost = "/connectbridge"
    events, retry, dead = ("connectbridge.events", "connectbridge.retry", "connectbridge.dlx")
    definition = {
        "users": [], "vhosts": [{"name": vhost}], "permissions": [], "topic_permissions": [],
        "exchanges": [{"name": name, "vhost": vhost, "type": "topic", "durable": True,
                       "auto_delete": False, "internal": False, "arguments": {}}
                      for name in (events, retry, dead)],
        "queues": [], "bindings": [],
        "policies": [{"vhost": vhost, "name": "safe-dead-letter", "priority": 10, "apply-to": "quorum_queues",
                      "pattern": r"^billing\.(requests|results)(\.retry\.[1-3])?$",
                      "definition": {"dead-letter-strategy": "at-least-once", "overflow": "reject-publish"}}],
    }

    for username, incoming, outgoing in (("billing", "requests", "results"), ("middleware", "results", "requests"),
                                        ("operator", "", "")):
        salt = secrets.token_bytes(4)
        hashed = base64.b64encode(salt + hashlib.sha256(salt + values[f"CB_RABBIT_{username.upper()}_PASSWORD"].encode())
                                  .digest()).decode()
        definition["users"].append({"name": username, "password_hash": hashed,
                                    "hashing_algorithm": "rabbit_password_hashing_sha256", "tags": []})
        operator = username == "operator"
        definition["permissions"].append({
            "user": username, "vhost": vhost, "configure": "^$",
            "read": r"^billing\.(requests|results)\.dlq$" if operator else rf"^billing\.{incoming}$",
            "write": r"^connectbridge\.events$" if operator else r"^connectbridge\.(events|retry|dlx)$",
        })
        for exchange, routing in (
            (events, r"^billing\.(requests|results)$" if operator else rf"^billing\.{outgoing}$"),
            (retry, "^$" if operator else rf"^billing\.{incoming}\.retry\.[1-3]$"),
            (dead, "^$" if operator else rf"^billing\.{incoming}\.dlq$"),
        ):
            definition["topic_permissions"].append({"user": username, "vhost": vhost, "exchange": exchange,
                                                     "write": routing, "read": "^$"})

    for queue in ("billing.requests", "billing.results"):
        for name, source, arguments in [
            (queue, events, {"x-dead-letter-exchange": dead, "x-dead-letter-routing-key": queue + ".dlq",
                             "x-delivery-limit": 4}),
            (queue + ".dlq", dead, {"x-delivery-limit": -1}),
            *((f"{queue}.retry.{n}", retry, {"x-message-ttl": retry_base_ms * 2 ** (n - 1),
                                             "x-dead-letter-exchange": events, "x-dead-letter-routing-key": queue})
              for n in range(1, 4)),
        ]:
            definition["queues"].append({"name": name, "vhost": vhost, "durable": True,
                                          "auto_delete": False, "arguments": {"x-queue-type": "quorum", **arguments}})
            definition["bindings"].append({"source": source, "vhost": vhost, "destination": name,
                                           "destination_type": "queue", "routing_key": name, "arguments": {}})
    return definition


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry-base-ms", type=int, default=2000)
    args = parser.parse_args()
    if not 250 <= args.retry_base_ms <= 60000:
        parser.error("retry base must be between 250 and 60000 milliseconds")

    root = Path(__file__).resolve().parents[2]
    env_file = root / "deployment/docker/.env.phase8"
    data = root / "data/phase8-rabbit"
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    keys = ["CB_RABBIT_BILLING_PASSWORD", "CB_RABBIT_MIDDLEWARE_PASSWORD", "CB_RABBIT_OPERATOR_PASSWORD"]
    try:
        fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w") as stream:
            stream.write((root / "deployment/docker/.env.phase6").read_text())
            for key in keys:
                stream.write(f"{key}={secrets.token_hex(32)}\n")
    if env_file.stat().st_mode & 0o077:
        raise SystemExit("Phase 8 environment file must be private")
    values = dict(line.split("=", 1) for line in env_file.read_text().splitlines() if line and not line.startswith("#"))
    definition = build_definitions(values, args.retry_base_ms)
    target = data / "definitions.json"
    candidate = data / "definitions.json.tmp"
    with candidate.open("x") as stream:
        json.dump(definition, stream, indent=2)
    candidate.chmod(0o444)  # The private parent directory protects the host copy.
    candidate.replace(target)
    print("Generated Phase 8 local broker definitions")


if __name__ == "__main__":
    main()
