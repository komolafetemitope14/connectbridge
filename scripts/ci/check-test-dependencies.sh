#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECKER="$ROOT/scripts/ci/wait-for-dependency.py"

TIMEOUT="${CB_CI_DEPENDENCY_TIMEOUT:-60}"

printf '=== ConnectBridge CI dependency preflight ===\n'

status=0

printf '\nChecking PostgreSQL test endpoint...\n'

if ! python3 "$CHECKER" \
    --host 127.0.0.1 \
    --port 55432 \
    --timeout "$TIMEOUT"; then
    status=1
fi

printf '\nChecking RabbitMQ test endpoint...\n'

if ! python3 "$CHECKER" \
    --host 127.0.0.1 \
    --port 5678 \
    --timeout "$TIMEOUT"; then
    status=1
fi

if (( status != 0 )); then
    printf '\nFAIL: Required CI dependencies unavailable.\n' >&2
    printf 'Provision isolated test infrastructure before Maven.\n' >&2
    exit 1
fi

printf '\nPASS: Both CI dependency TCP endpoints reachable.\n'
