#!/usr/bin/env python3
"""Generate independent, disposable ConnectBridge CI fixtures."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[2]

KEYS = (
    "CB_POSTGRES_PASSWORD",
    "CB_CRM_APP_PASSWORD",
    "CB_CRM_MIGRATION_PASSWORD",
    "CB_INVENTORY_APP_PASSWORD",
    "CB_INVENTORY_MIGRATION_PASSWORD",
    "CB_BILLING_APP_PASSWORD",
    "CB_BILLING_MIGRATION_PASSWORD",
    "CB_MIDDLEWARE_APP_PASSWORD",
    "CB_MIDDLEWARE_MIGRATION_PASSWORD",
    "CB_RABBIT_BILLING_PASSWORD",
    "CB_RABBIT_MIDDLEWARE_PASSWORD",
    "CB_RABBIT_OPERATOR_PASSWORD",
)


def load_broker_generator():
    source = ROOT / "messaging/rabbitmq/generate-local.py"

    spec = importlib.util.spec_from_file_location(
        "connectbridge_broker_generator", source
    )

    if spec is None or spec.loader is None:
        raise RuntimeError("Broker generator unavailable")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module.build_definitions


def generate(output):
    output = output.resolve()
    allowed = (ROOT / "logs/phase14").resolve()

    if not output.is_relative_to(allowed):
        raise ValueError(
            "Fixture directory must be under logs/phase14"
        )

    output.mkdir(mode=0o700, parents=False, exist_ok=False)

    values = {
        key: secrets.token_hex(32)
        for key in KEYS
    }

    definitions = load_broker_generator()(values, 2000)

    if (
        len(definitions["users"]) != 3
        or len(definitions["exchanges"]) != 3
        or len(definitions["queues"]) != 10
    ):
        raise RuntimeError("Unexpected broker topology")

    target = output / "definitions.json"

    with target.open("x") as stream:
        json.dump(definitions, stream, indent=2)
        stream.write("\n")

    # RabbitMQ runs as UID 999. The private parent
    # directory protects the host-side definitions.
    target.chmod(0o444)

    env_file = output / "ci.env"

    with env_file.open("x") as stream:
        for key, value in values.items():
            stream.write(f"{key}={value}\n")

        stream.write("CB_RABBIT_HOST=127.0.0.1\n")
        stream.write("CB_RABBIT_PORT=5678\n")
        stream.write(
            f"CB_CI_RABBIT_DEFINITIONS='{target}'\n"
        )

    env_file.chmod(0o600)

    return {
        "credential_count": len(values),
        "broker_users": len(definitions["users"]),
        "broker_exchanges": len(definitions["exchanges"]),
        "broker_queues": len(definitions["queues"]),
        "status": "PASS",
    }


def main():
    os.umask(0o077)

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    result = generate(args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
