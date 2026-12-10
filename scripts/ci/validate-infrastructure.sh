#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

command -v terraform >/dev/null
command -v python3 >/dev/null
command -v timeout >/dev/null

export TF_IN_AUTOMATION=1
export TF_INPUT=0
export CHECKPOINT_DISABLE=1

printf '\n=== Terraform version ===\n'
terraform version

printf '\n=== Terraform source formatting ===\n'

python3 - <<'PY'
import subprocess
from pathlib import Path

raw = subprocess.check_output([
    "git", "ls-files", "-z",
    "--cached", "--others", "--exclude-standard",
    "--", "*.tf", "*.tfvars",
])

files = sorted({
    Path(item.decode())
    for item in raw.split(b"\0")
    if item
})

if not files:
    raise SystemExit("ERROR: No Terraform source files found")

failures = []

for path in files:
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f"ERROR: Invalid source path: {path}")

    result = subprocess.run(
        [
            "timeout", "30s",
            "terraform", "fmt",
            "-check", "-diff", str(path),
        ],
        check=False,
    )

    if result.returncode:
        failures.append(str(path))
        print(f"FAIL: {path}", flush=True)
    else:
        print(f"PASS: {path}", flush=True)

print(f"Terraform files checked: {len(files)}")
print(f"Terraform formatting failures: {len(failures)}")

if failures:
    raise SystemExit(1)

print("PASS: Terraform source formatting")
PY
