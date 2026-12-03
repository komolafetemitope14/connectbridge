#!/usr/bin/env python3
"""Create the private environment file consumed only by the Middleware container."""
import json

from provision import PRIVATE, ROOT, write_new


def main():
    secrets = json.loads((PRIVATE / "test-identities.json").read_text())["services"]
    broker_env = ROOT / "deployment/docker/.env.phase8"
    broker = dict(line.split("=", 1) for line in broker_env.read_text().splitlines()
                  if line.startswith("CB_RABBIT_OPERATOR_PASSWORD="))
    env = {
        "CONNECTBRIDGE_CRM_CLIENT_SECRET": secrets["middleware-crm"],
        "CONNECTBRIDGE_INVENTORY_CLIENT_SECRET": secrets["middleware-inventory"],
        "CONNECTBRIDGE_REPLAY_BROKER_PASSWORD": broker["CB_RABBIT_OPERATOR_PASSWORD"],
    }
    write_new(ROOT / "deployment/docker/.env.phase9-apps",
              "".join(f"{name}={value}\n" for name, value in env.items()))


if __name__ == "__main__":
    main()
