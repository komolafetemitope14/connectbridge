#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in python3 trivy git timeout; do
    command -v "$tool" >/dev/null
done

export GOMAXPROCS=2
export GOMEMLIMIT=768MiB

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-security-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

printf 'Security evidence: %s\n' "$EVIDENCE"

MODE="${1:-source}"

case "$MODE" in
    source|java)
        ;;
    *)
        printf 'ERROR: Unsupported assessment scope: %s\n' "$MODE" >&2
        exit 2
        ;;
esac

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Assessment exit code: %s\n' "$rc"
    printf 'Security evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

printf '%s\n' "$MODE" > "$EVIDENCE/scope.txt"

git rev-parse HEAD > "$EVIDENCE/baseline-commit.txt"

trivy --version > "$EVIDENCE/trivy-version.txt"

RUN_ID="phase14-ci-$(date -u +%Y%m%dT%H%M%S%NZ)"

printf '%s\n' "$RUN_ID" > "$EVIDENCE/run-id.txt"

printf 'Collecting %s assessment\n' "$MODE"

RC=0

timeout 900s python3 security/trivy/assess.py \
    --assignment a \
    --run-id "$RUN_ID" \
    --evidence-root "$EVIDENCE/assessment" \
    "$MODE" \
    > "$EVIDENCE/private-assessment.log" 2>&1 || RC=$?

if (( RC != 0 )); then
    printf 'ERROR: Assessment execution failed.\n' >&2
    printf 'Inspect the protected local evidence.\n' >&2
    exit "$RC"
fi

printf 'Assessment command completed successfully.\n'
printf 'Security policy decision: NOT EVALUATED\n'
