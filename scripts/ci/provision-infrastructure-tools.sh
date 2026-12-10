#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

test "${GITHUB_ACTIONS:-false}" = true
test "$(uname -s)" = Linux
test "$(uname -m)" = x86_64
test -n "${GITHUB_PATH:-}"

for tool in curl tar unzip python3 sha256sum timeout git; do
    command -v "$tool" >/dev/null
done

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-infra-tools-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Infrastructure provisioning exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

BIN="$EVIDENCE/bin"

mkdir -p "$BIN"

download() {
    timeout 600s curl \
        --fail \
        --silent \
        --show-error \
        --location \
        --proto '=https' \
        --proto-redir '=https' \
        --connect-timeout 20 \
        --max-time 550 \
        "$1" \
        --output "$2"
}

verify_archive() {
    python3 - "$1" "$2" <<'PY'
import hashlib
from pathlib import Path
import re
import sys

archive = Path(sys.argv[1])
checksums = Path(sys.argv[2])

matches = []

for line in checksums.read_text().splitlines():
    fields = line.split()

    if len(fields) == 2:
        if fields[1].lstrip("*") == archive.name:
            matches.append(fields[0])

if len(matches) != 1:
    raise SystemExit("Missing or duplicate checksum")

expected = matches[0].lower()

if not re.fullmatch(r"[0-9a-f]{64}", expected):
    raise SystemExit("Invalid checksum")

with archive.open("rb") as stream:
    actual = hashlib.file_digest(stream, "sha256").hexdigest()

if actual != expected:
    raise SystemExit("Archive checksum mismatch")

print("PASS:", archive.name)
PY
}

printf '\n=== Terraform provisioning ===\n'

TF_VERSION=1.17.2
TF_ARCHIVE="terraform_${TF_VERSION}_linux_amd64.zip"
TF_SUMS="terraform_${TF_VERSION}_SHA256SUMS"
TF_BASE="https://releases.hashicorp.com/terraform/$TF_VERSION"

download "$TF_BASE/$TF_ARCHIVE" "$EVIDENCE/$TF_ARCHIVE"
download "$TF_BASE/$TF_SUMS" "$EVIDENCE/$TF_SUMS"

verify_archive "$EVIDENCE/$TF_ARCHIVE" "$EVIDENCE/$TF_SUMS"

unzip -q "$EVIDENCE/$TF_ARCHIVE" terraform -d "$BIN"

printf '\n=== Helm provisioning ===\n'

HELM_VERSION=4.3.2
HELM_ARCHIVE="helm-v${HELM_VERSION}-linux-amd64.tar.gz"
HELM_BASE="https://get.helm.sh"

download "$HELM_BASE/$HELM_ARCHIVE" "$EVIDENCE/$HELM_ARCHIVE"

download "$HELM_BASE/$HELM_ARCHIVE.sha256sum" \
    "$EVIDENCE/$HELM_ARCHIVE.sha256sum"

verify_archive \
    "$EVIDENCE/$HELM_ARCHIVE" \
    "$EVIDENCE/$HELM_ARCHIVE.sha256sum"

tar -xzf "$EVIDENCE/$HELM_ARCHIVE" \
    -C "$BIN" \
    --strip-components=1 \
    linux-amd64/helm

printf '\n=== Promtool provisioning ===\n'

PROM_VERSION=3.16.0
PROM_ARCHIVE="prometheus-${PROM_VERSION}.linux-amd64.tar.gz"

PROM_BASE="https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}"

download "$PROM_BASE/$PROM_ARCHIVE" "$EVIDENCE/$PROM_ARCHIVE"
download "$PROM_BASE/sha256sums.txt" "$EVIDENCE/prometheus-sha256sums.txt"

verify_archive \
    "$EVIDENCE/$PROM_ARCHIVE" \
    "$EVIDENCE/prometheus-sha256sums.txt"

tar -xzf "$EVIDENCE/$PROM_ARCHIVE" \
    -C "$BIN" \
    --strip-components=1 \
    "prometheus-${PROM_VERSION}.linux-amd64/promtool"

printf '\n=== Ansible provisioning ===\n'

python3 -m venv "$EVIDENCE/venv"

timeout 300s "$EVIDENCE/venv/bin/python" -m pip \
    --disable-pip-version-check \
    install \
    "ansible-core==2.20.1" \
    "PyYAML==6.0.3"

export PATH="$BIN:$EVIDENCE/venv/bin:$PATH"

terraform version > "$EVIDENCE/terraform-version.txt"
helm version --short > "$EVIDENCE/helm-version.txt"
promtool --version > "$EVIDENCE/promtool-version.txt" 2>&1
ansible-playbook --version > "$EVIDENCE/ansible-version.txt"

grep -Fq "Terraform v$TF_VERSION" "$EVIDENCE/terraform-version.txt"
grep -Fq "v$HELM_VERSION" "$EVIDENCE/helm-version.txt"
grep -Fq "version $PROM_VERSION" "$EVIDENCE/promtool-version.txt"
grep -Fq "core 2.20.1" "$EVIDENCE/ansible-version.txt"

sha256sum \
    "$BIN/terraform" \
    "$BIN/helm" \
    "$BIN/promtool" \
    > "$EVIDENCE/binaries.sha256"

printf '%s\n' "$BIN" >> "$GITHUB_PATH"
printf '%s\n' "$EVIDENCE/venv/bin" >> "$GITHUB_PATH"

printf '\nPASS: Hosted infrastructure tools provisioned\n'
