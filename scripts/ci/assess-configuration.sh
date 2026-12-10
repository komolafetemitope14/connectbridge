#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in trivy python3 git timeout sha256sum realpath; do
    command -v "$tool" >/dev/null
done

test "$#" -eq 1

RENDER="$(realpath "$1")"

case "$RENDER" in
    "$ROOT"/logs/phase14/ci-helm-*) ;;
    *)
        printf 'Invalid Helm evidence directory\n' >&2
        exit 2
        ;;
esac

test "$(cat "$RENDER/final-exit-code.txt")" = 0

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-configuration-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT
    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Configuration assessment exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"
    exit "$rc"
}

trap finish EXIT

export GOMAXPROCS=2
export GOMEMLIMIT=768MiB

# Remove inherited scanner configuration overrides.
while IFS= read -r variable; do
    unset "$variable"
done < <(compgen -e | grep '^TRIVY_' || true)

TRIVY="$(realpath "$(command -v trivy)")"

test -f "$TRIVY"
test -x "$TRIVY"

EXPECTED_SCANNER_SHA256="6a972c69606c7b3ea4c6bdcc6fc9332ea9ad38381624310c1e85cc77345909f3"

printf '%s  %s\n' \
    "$EXPECTED_SCANNER_SHA256" "$TRIVY" \
    | sha256sum --check

mkdir -m 700 "$EVIDENCE/trivy-cache"

printf 'PASS: Approved scanner executable verified\n'
printf 'PASS: Isolated scanner cache created\n'

"$TRIVY" --version > "$EVIDENCE/scanner-version.txt"

grep -Fxq 'Version: 0.76.2' \
    "$EVIDENCE/scanner-version.txt"

sha256sum "$TRIVY" > "$EVIDENCE/scanner-sha256.txt"

read -r RECORDED_SCANNER_SHA256 _ \
    < "$EVIDENCE/scanner-sha256.txt"

test "$RECORDED_SCANNER_SHA256" = "$EXPECTED_SCANNER_SHA256"

python3 scripts/ci/helm_evidence.py verify "$RENDER"
cp "$RENDER/helm-integrity.json" "$EVIDENCE/helm-integrity.json"
printf '%s\n' "$RENDER" > "$EVIDENCE/render-source.txt"

printf '[]\n' > "$EVIDENCE/scan-status.json"

printf '\nPASS: Scanner identity recorded\n'

mkdir -p "$EVIDENCE/input/helm"
mkdir -p "$EVIDENCE/input/terraform"
mkdir -p "$EVIDENCE/input/dockerfiles"

python3 - "$RENDER" "$EVIDENCE" <<'PY'
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

render = Path(sys.argv[1])
evidence = Path(sys.argv[2])

root = Path.cwd()

inventory = {}

def export(source, destination):
    if not source.is_file() or source.is_symlink():
        raise SystemExit(f"Invalid input: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)

    inventory[str(destination.relative_to(evidence))] = {
        "source": str(source.relative_to(root)),
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }

profiles = (
    "data", "identity", "messaging", "app", "gateway",
    "observability", "metrics",
)

for profile in profiles:
    name = f"connectbridge-{profile}.yaml"

    export(
        render / name,
        evidence / "input/helm" / name,
    )

raw = subprocess.check_output([
    "git", "ls-files", "-z",
    "--cached", "--others", "--exclude-standard",
])

paths = sorted({
    Path(item.decode())
    for item in raw.split(b"\0")
    if item
})

terraform_count = 0
dockerfile_count = 0

for path in paths:
    if (
        path.is_relative_to("infrastructure/terraform")
        and path.suffix in {".tf", ".tfvars"}
    ):
        export(
            root / path,
            evidence / "input/terraform" / path,
        )
        terraform_count += 1

    elif (
        path.name == "Dockerfile"
        or path.name.startswith("Dockerfile.")
        or path.name.endswith(".Dockerfile")
    ):
        export(
            root / path,
            evidence / "input/dockerfiles" / path,
        )
        dockerfile_count += 1

if terraform_count == 0 or dockerfile_count == 0:
    raise SystemExit("Incomplete configuration inventory")

result = {
    "helm_releases": len(profiles),
    "terraform_files": terraform_count,
    "dockerfiles": dockerfile_count,
    "files": inventory,
}

(evidence / "input-inventory.json").write_text(
    json.dumps(result, indent=2) + "\n"
)

print("Helm releases:", len(profiles))
print("Terraform files:", terraform_count)
print("Dockerfiles:", dockerfile_count)
PY

for scope in helm terraform dockerfiles; do
    printf '\n=== Configuration scan: %s ===\n' "$scope"

    RC=0

    timeout 300s "$TRIVY" \
        --config "" \
        --cache-dir "$EVIDENCE/trivy-cache" \
        config \
        --skip-version-check \
        --disable-telemetry \
        --skip-check-update \
        --ignorefile "" \
        --format json \
        --exit-code 0 \
        --output "$EVIDENCE/$scope.json" \
        "$EVIDENCE/input/$scope" \
        > "$EVIDENCE/$scope.log" 2>&1 || RC=$?

    python3 - "$EVIDENCE" "$scope" "$RC" <<'PY'
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
scope = sys.argv[2]
rc = int(sys.argv[3])

status_path = root / "scan-status.json"
statuses = json.loads(status_path.read_text())

report = root / f"{scope}.json"
log = root / f"{scope}.log"

valid = rc == 0 and report.is_file() and report.stat().st_size > 0

entry = {
    "scan": scope,
    "status": "scanned" if valid else "failed",
    "exit_code": rc,
    "completed_at": datetime.now(timezone.utc).isoformat(),
    "report_sha256": (
        hashlib.sha256(report.read_bytes()).hexdigest()
        if report.is_file() else None
    ),
    "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
}

statuses.append(entry)

status_path.write_text(
    json.dumps(statuses, indent=2) + "\n"
)

if not valid:
    raise SystemExit(2)
PY

    printf 'PASS: %s scanner execution\n' "$scope"
done

python3 - "$EVIDENCE" <<'PY'
from collections import Counter
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
summary = {}

for scope in ("helm", "terraform", "dockerfiles"):
    report = json.loads(
        (root / f"{scope}.json").read_text()
    )

    results = report.get("Results")

    if not isinstance(results, list) or not results:
        raise SystemExit(f"Missing scan results: {scope}")

    counts = Counter()
    findings = []

    for result in results:
        for finding in result.get("Misconfigurations") or []:
            if finding.get("Status") != "FAIL":
                continue

            severity = finding.get("Severity", "UNKNOWN")
            counts[severity] += 1

            findings.append({
                "target": result.get("Target"),
                "id": finding.get("ID"),
                "severity": severity,
                "title": finding.get("Title"),
            })

    summary[scope] = {
        "result_targets": len(results),
        "severity": dict(counts),
        "findings": findings,
    }

(root / "configuration-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
PY


printf '\n=== Assessment integrity verification ===\n'

python3 - "$EVIDENCE" "$ROOT" <<'PY'
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
repository = Path(sys.argv[2])


def digest(path):
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f"Invalid evidence file: {path}")

    return hashlib.sha256(path.read_bytes()).hexdigest()


inventory = json.loads(
    (root / "input-inventory.json").read_text()
)

expected = inventory["files"]

actual = {
    str(path.relative_to(root))
    for path in (root / "input").rglob("*")
    if path.is_file() or path.is_symlink()
}

if actual != set(expected):
    raise SystemExit("Configuration input inventory differs")

for name, entry in expected.items():
    if digest(root / name) != entry["sha256"]:
        raise SystemExit(f"Scanned input changed: {name}")

    if digest(repository / entry["source"]) != entry["sha256"]:
        raise SystemExit(f"Original input changed: {name}")

statuses = json.loads(
    (root / "scan-status.json").read_text()
)

scopes = ("helm", "terraform", "dockerfiles")

if [row["scan"] for row in statuses] != list(scopes):
    raise SystemExit("Scanner execution inventory differs")

for row in statuses:
    scope = row["scan"]

    if row["status"] != "scanned" or row["exit_code"] != 0:
        raise SystemExit(f"Scanner execution failed: {scope}")

    if digest(root / f"{scope}.json") != row["report_sha256"]:
        raise SystemExit(f"Scanner report changed: {scope}")

    if digest(root / f"{scope}.log") != row["log_sha256"]:
        raise SystemExit(f"Scanner log changed: {scope}")

scanner_hash, scanner_path = (
    root / "scanner-sha256.txt"
).read_text().strip().split(maxsplit=1)

if digest(Path(scanner_path)) != scanner_hash:
    raise SystemExit("Scanner executable changed")

files = (
    "input-inventory.json",
    "configuration-summary.json",
    "scanner-version.txt",
    "scanner-sha256.txt",
    "render-source.txt",
    "helm-integrity.json",
    "scan-status.json",
    *(f"{scope}.{suffix}"
      for scope in scopes
      for suffix in ("json", "log")),
)

manifest = {
    "schema": 1,
    "evaluation_scope": "portable-ci-configuration",
    "completed_at": datetime.now(timezone.utc).isoformat(),
    "scanner_version": "0.76.2",
    "scanner_sha256": scanner_hash,
    "input_count": len(expected),
    "scan_flags": [
        "--config", "",
        "--skip-version-check",
        "--disable-telemetry",
        "--skip-check-update",
        "--ignorefile", "",
        "--format", "json",
        "--exit-code", "0",
    ],
    "checksums": {
        name: digest(root / name)
        for name in files
    },
}

(root / "assessment-integrity.json").write_text(
    json.dumps(manifest, indent=2) + "\n"
)

print("PASS: Configuration input integrity")
print("PASS: Scanner execution integrity")
print("PASS: Scanner executable integrity")
print("PASS: Assessment integrity manifest")
print("Verified inputs:", len(expected))
print("Bound evidence files:", len(files))
PY

printf '\nPASS: Configuration assessment execution\n'
printf 'Policy enforcement: NOT YET EVALUATED\n'
