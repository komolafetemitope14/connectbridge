#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

VERSION=0.76.2

EXPECTED_BINARY_SHA256="6a972c69606c7b3ea4c6bdcc6fc9332ea9ad38381624310c1e85cc77345909f3"

MODE="${1:-download}"

test "$#" -le 1
test "$(uname -s)" = Linux
test "$(uname -m)" = x86_64

case "$MODE" in
    local)
        test "${GITHUB_ACTIONS:-false}" != true
        ;;
    download)
        ;;
    *)
        printf 'Unsupported provisioning mode\n' >&2
        exit 2
        ;;
esac

for tool in sha256sum python3 git timeout realpath; do
    command -v "$tool" >/dev/null
done

if [[ "${GITHUB_ACTIONS:-false}" = true ]]; then
    test -n "${GITHUB_PATH:-}"
fi

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d \
    "$ROOT/logs/phase14/ci-configuration-tools-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT
    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Configuration provisioning exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"
    exit "$rc"
}

trap finish EXIT

BIN="$EVIDENCE/bin"

mkdir -p "$BIN"

printf '%s\n' "$MODE" > "$EVIDENCE/provisioning-mode.txt"

verify_binary() {
    printf '%s  %s\n' \
        "$EXPECTED_BINARY_SHA256" "$1" \
        | sha256sum --check
}

if [[ "$MODE" = local ]]; then
    INSTALLED="$(realpath "$(command -v trivy)")"

    test -f "$INSTALLED"
    test -x "$INSTALLED"

    verify_binary "$INSTALLED"

    cp -- "$INSTALLED" "$BIN/trivy"

else
    for tool in curl tar; do
        command -v "$tool" >/dev/null
    done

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

    download "$BASE/$ARCHIVE" "$EVIDENCE/$ARCHIVE"

    download "$BASE/$CHECKSUMS" "$EVIDENCE/$CHECKSUMS"

    python3 - "$EVIDENCE" "$ARCHIVE" "$CHECKSUMS" <<'PY'
import hashlib
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
archive = root / sys.argv[2]
checksums = root / sys.argv[3]

matches = []

for line in checksums.read_text().splitlines():
    fields = line.split()

    if len(fields) == 2:
        if fields[1].lstrip("*") == archive.name:
            matches.append(fields[0].lower())

if len(matches) != 1:
    raise SystemExit("Missing or duplicate archive checksum")

if not re.fullmatch(r"[0-9a-f]{64}", matches[0]):
    raise SystemExit("Invalid archive checksum")

with archive.open("rb") as stream:
    actual = hashlib.file_digest(stream, "sha256").hexdigest()

if actual != matches[0]:
    raise SystemExit("Trivy archive checksum mismatch")

print("PASS: Published archive checksum")
PY

    tar -xzf "$EVIDENCE/$ARCHIVE" \
        -C "$BIN" trivy

fi

test -f "$BIN/trivy"
test ! -L "$BIN/trivy"

chmod 755 "$BIN/trivy"

verify_binary "$BIN/trivy"

while IFS= read -r variable; do
    unset "$variable"
done < <(compgen -e | grep '^TRIVY_' || true)

timeout 30s "$BIN/trivy" --version \
    > "$EVIDENCE/trivy-version.txt"

grep -Fxq "Version: $VERSION" \
    "$EVIDENCE/trivy-version.txt"

sha256sum "$BIN/trivy" \
    > "$EVIDENCE/binary.sha256"

printf '%s\n' "$BIN" \
    > "$EVIDENCE/tool-path.txt"

python3 - "$EVIDENCE" "$VERSION" "$MODE" <<'PY'
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])

checksum = (
    root / "binary.sha256"
).read_text().split()[0]

result = {
    "schema": 1,
    "purpose": "portable-ci-configuration",
    "scanner": "trivy",
    "version": sys.argv[2],
    "mode": sys.argv[3],
    "binary_sha256": checksum,
    "checks_source_required": "embedded",
    "vulnerability_database_downloaded": False,
    "java_database_downloaded": False,
    "completed_at": datetime.now(timezone.utc).isoformat(),
}

(root / "provisioning-summary.json").write_text(
    json.dumps(result, indent=2) + "\n"
)

print(json.dumps(result, indent=2))
PY

if [[ "${GITHUB_ACTIONS:-false}" = true ]]; then
    printf '%s\n' "$BIN" >> "$GITHUB_PATH"
fi

printf '\nPASS: Pinned configuration scanner provisioned\n'
