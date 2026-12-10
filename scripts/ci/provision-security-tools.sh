#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

VERSION=0.76.2

for tool in curl tar sha256sum python3 git timeout; do
    command -v "$tool" >/dev/null
done

test "$(uname -s)" = Linux
test "$(uname -m)" = x86_64

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-security-tools-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Provisioning exit code: %s\n' "$rc"
    printf 'Provisioning evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

BIN="$EVIDENCE/bin"

mkdir -p "$BIN"

ARCHIVE="trivy_${VERSION}_Linux-64bit.tar.gz"
CHECKSUMS="trivy_${VERSION}_checksums.txt"

BASE="https://github.com/aquasecurity/trivy/releases/download/v${VERSION}"

download() {
    timeout 180s curl \
        --fail \
        --silent \
        --show-error \
        --location \
        --proto '=https' \
        --proto-redir '=https' \
        --connect-timeout 15 \
        --max-time 160 \
        --retry 2 \
        "$1" \
        --output "$2"
}

MODE="${1:-download}"

case "$MODE" in
    local)
        test "${GITHUB_ACTIONS:-false}" != true
        command -v trivy >/dev/null

        INSTALLED="$(command -v trivy)"

        test -f "$INSTALLED"
        test -x "$INSTALLED"

        cp -- "$INSTALLED" "$BIN/trivy"
        chmod 755 "$BIN/trivy"

        export PATH="$BIN:$PATH"

        printf 'Using existing local Trivy installation\\n'
        ;;
    download)
printf '\n=== Download pinned Trivy release ===\n'

download "$BASE/$ARCHIVE" "$EVIDENCE/$ARCHIVE"
download "$BASE/$CHECKSUMS" "$EVIDENCE/$CHECKSUMS"

python3 - "$EVIDENCE" "$ARCHIVE" "$CHECKSUMS" <<'PY'
import hashlib
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
archive = sys.argv[2]
checksums = sys.argv[3]

matches = []

for line in (root / checksums).read_text().splitlines():
    fields = line.split()

    if len(fields) == 2 and fields[1].lstrip("*") == archive:
        matches.append(fields[0])

assert len(matches) == 1, "Missing or duplicate archive checksum"
assert re.fullmatch(r"[a-fA-F0-9]{64}", matches[0])

with (root / archive).open("rb") as stream:
    actual = hashlib.file_digest(stream, "sha256").hexdigest()

assert actual == matches[0].lower(), "Archive checksum mismatch"

print("PASS: Trivy release archive checksum")
PY

tar -xzf "$EVIDENCE/$ARCHIVE" \
    -C "$BIN" trivy

chmod 755 "$BIN/trivy"

export PATH="$BIN:$PATH"

        ;;
    *)
        printf 'Unsupported provisioning mode\\n' >&2
        exit 2
        ;;
esac

trivy --version > "$EVIDENCE/trivy-version.txt"

grep -Fxq "Version: $VERSION" \
    "$EVIDENCE/trivy-version.txt"

sha256sum "$BIN/trivy" \
    > "$EVIDENCE/binary.sha256"

export GOMAXPROCS=2
export GOMEMLIMIT=768MiB

CACHE="$ROOT/logs/trivy-cache"

mkdir -p "$CACHE"

git check-ignore -q "$CACHE"

if [[ "$MODE" = download ]]; then
printf '\n=== Provision vulnerability database ===\n'

timeout 300s trivy \
    --config "" \
    --cache-dir "$CACHE" \
    image \
    --skip-version-check \
    --disable-telemetry \
    --download-db-only \
    --no-progress \
    > "$EVIDENCE/vulnerability-db.log" 2>&1

printf '\n=== Provision Java database ===\n'

timeout 420s trivy \
    --config "" \
    --cache-dir "$CACHE" \
    image \
    --skip-version-check \
    --disable-telemetry \
    --download-java-db-only \
    --no-progress \
    > "$EVIDENCE/java-db.log" 2>&1

else
    printf "Using existing local databases\n"
fi

python3 - "$CACHE" "$EVIDENCE" <<'PY'
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

cache = Path(sys.argv[1])
evidence = Path(sys.argv[2])
now = datetime.now(timezone.utc)

result = {}

for name, filename, maximum_hours in (
    ("db", "trivy.db", 48),
    ("java-db", "trivy-java.db", 96),
):
    directory = cache / name
    metadata = json.loads(
        (directory / "metadata.json").read_text()
    )

    updated = datetime.fromisoformat(metadata["UpdatedAt"])
    age = (now - updated).total_seconds() / 3600
    size = (directory / filename).stat().st_size

    assert 0 <= age <= maximum_hours, f"{name}: stale database"
    assert size > 0, f"{name}: empty database"

    result[name] = {
        "updated_at": updated.isoformat(),
        "age_hours": round(age, 3),
        "file_bytes": size,
    }

(evidence / "database-summary.json").write_text(
    json.dumps(result, indent=2) + "\n"
)

print(json.dumps(result, indent=2))
PY

if [[ "${GITHUB_ACTIONS:-false}" = true ]]; then
    test -n "${GITHUB_PATH:-}"
    printf '%s\n' "$BIN" >> "$GITHUB_PATH"
fi

printf '%s\n' "$BIN" > "$EVIDENCE/tool-path.txt"

printf '\nPASS: Security tools provisioned\n'
