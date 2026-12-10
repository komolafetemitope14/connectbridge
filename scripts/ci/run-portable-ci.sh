#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in docker python3 java timeout; do
    command -v "$tool" >/dev/null
done

docker compose version

mkdir -p "$ROOT/logs/phase14"

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/portable-ci-XXXXXXXX")"
FIXTURES="$EVIDENCE/fixtures"

record_early_failure() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"

    printf 'Final exit code: %s\n' "$rc"
    exit "$rc"
}

trap record_early_failure EXIT

if [[ "${GITHUB_ACTIONS:-false}" == true ]]; then
    printf 'ci_evidence=%s\n' "$EVIDENCE" >> "$GITHUB_OUTPUT"
fi

PROJECT="connectbridge-ci-$(date -u +%Y%m%d%H%M%S)-$$"

printf 'CI project: %s\n' "$PROJECT"
printf 'Evidence: %s\n' "$EVIDENCE"

AVAILABLE_MB="$(awk '/MemAvailable:/ {print int($2/1024)}' /proc/meminfo)"
DISK_MB="$(df -Pm . | awk 'NR==2 {print $4}')"

if (( AVAILABLE_MB < 3072 || DISK_MB < 5120 )); then
    printf 'ERROR: Insufficient resource headroom.\n' >&2
    exit 1
fi

test -z "$(docker ps -aq \
    --filter "label=com.docker.compose.project=$PROJECT")"

test -z "$(docker volume ls -q \
    --filter "label=com.docker.compose.project=$PROJECT")"

python3 - <<'PY'
import socket

for port in (55432, 5678):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
        print(f"PASS: CI port {port} available")
PY

# Reject inherited application settings.
while IFS= read -r key; do
    unset "$key"
done < <(compgen -v | grep '^CB_' || true)

python3 scripts/ci/generate-fixtures.py \
    --output "$FIXTURES" \
    > "$EVIDENCE/fixture-summary.json"

git check-ignore -q "$FIXTURES/ci.env"
git check-ignore -q "$FIXTURES/definitions.json"

set -a
# CI credentials are generated dynamically at runtime.
# shellcheck source=/dev/null
source "$FIXTURES/ci.env"
set +a

if [[ "${GITHUB_ACTIONS:-false}" == true ]]; then
    while IFS='=' read -r key value; do
        if [[ "$key" == CB_*_PASSWORD ]]; then
            printf '::add-mask::%s\n' "$value"
        fi
    done < "$FIXTURES/ci.env"
fi

reg=(
    docker compose
    --env-file "$FIXTURES/ci.env"
    -p "$PROJECT"
    -f deployment/docker/compose.ci.yaml
)

cleanup() {
    local rc=$?
    trap - EXIT
    set +e

    printf '\n=== Scoped CI shutdown ===\n'

    "${reg[@]}" stop -t 30 rabbit db || rc=1

    docker ps -a \
        --filter "label=com.docker.compose.project=$PROJECT" \
        --format '{{.Names}} {{.Status}}' \
        > "$EVIDENCE/final-containers.txt" || rc=1

    local running
    running="$(docker ps -q \
        --filter "label=com.docker.compose.project=$PROJECT")" || rc=1

    if [[ -n "$running" ]]; then
        rc=1
    fi

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"


    printf 'Final exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${reg[@]}" config --quiet

printf '\n=== Build isolated CI images ===\n'

if ! timeout 300s "${reg[@]}" build db rabbit \
    > "$EVIDENCE/image-build.log" 2>&1; then
    printf 'ERROR: CI image build failed.\n' >&2
    exit 1
fi

printf '\n=== Start fresh CI dependencies ===\n'

"${reg[@]}" up -d \
    --no-build \
    --pull never \
    --wait \
    --wait-timeout 150 \
    db rabbit

"${reg[@]}" exec -T rabbit \
    rabbitmq-diagnostics -q check_running

"${reg[@]}" exec -T rabbit \
    rabbitmq-diagnostics -q check_local_alarms

export MAVEN_OPTS="${MAVEN_OPTS:--Xmx512m}"
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:--Xmx512m}"
export CB_CI_EVIDENCE_DIR="$EVIDENCE"

printf '\n=== Execute Java CI ===\n'

timeout --signal=TERM --kill-after=30s 600s \
    bash scripts/ci/java-verify.sh

test -s "$EVIDENCE/test-summary.json"

printf '\nPASS: Portable CI verification.\n'
