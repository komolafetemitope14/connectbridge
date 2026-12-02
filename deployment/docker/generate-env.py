"""Create a private local Compose environment file without replacing an existing one."""

import os
from pathlib import Path
import secrets

destination = Path(__file__).with_name(".env.phase6")
keys = ["CB_POSTGRES_PASSWORD"]
for service in ("CRM", "INVENTORY", "BILLING", "MIDDLEWARE"):
    keys.extend((f"CB_{service}_APP_PASSWORD", f"CB_{service}_MIGRATION_PASSWORD"))
try:
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    print(f"Using existing {destination.name}")
else:
    with os.fdopen(descriptor, "w") as stream:
        for key in keys:
            stream.write(f"{key}={secrets.token_hex(32)}\n")
    print(f"Created {destination.name}")
