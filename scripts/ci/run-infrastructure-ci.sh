#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-infrastructure-pipeline-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"

    printf 'Infrastructure pipeline exit code: %s\n' "$rc"
    printf 'Infrastructure pipeline evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

for check in \
    validate-infrastructure \
    validate-native-infrastructure \
    validate-helm \
    validate-prometheus
do
    printf '\n=== %s ===\n' "$check"

    RC=0

    bash "scripts/ci/$check.sh" \
        2>&1 | tee "$EVIDENCE/$check.log" || RC=$?

    printf '%s\n' "$RC" \
        > "$EVIDENCE/$check.exit-code"

    if (( RC != 0 )); then
        printf 'FAIL: %s returned %s\n' "$check" "$RC"
        exit "$RC"
    fi

    printf 'PASS: %s\n' "$check"
done

printf '\n=== Configuration security assessment ===\n'

RENDER="$(sed -n 's/^Evidence: //p' \
    "$EVIDENCE/validate-helm.log" | sort -u)"

test -d "$RENDER"
test "$(cat "$RENDER/final-exit-code.txt")" = 0

printf '%s\n' "$RENDER" > "$EVIDENCE/render-source.txt"

RC=0

bash scripts/ci/assess-configuration.sh "$RENDER" \
    2>&1 | tee "$EVIDENCE/configuration-assessment.log" || RC=$?

printf '%s\n' "$RC" > "$EVIDENCE/configuration-assessment.exit-code"

if (( RC != 0 )); then
    exit "$RC"
fi

ASSESSMENT="$(sed -n 's/^Evidence: //p' \
    "$EVIDENCE/configuration-assessment.log" | sort -u)"

test -d "$ASSESSMENT"

printf '%s\n' "$ASSESSMENT" > "$EVIDENCE/assessment-source.txt"

RC=0

python3 scripts/ci/configuration-gate.py \
    --configuration "$ASSESSMENT" \
    --render "$RENDER" \
    --output "$EVIDENCE/configuration-gate-status.json" \
    2>&1 | tee "$EVIDENCE/configuration-gate.log" || RC=$?

printf '%s\n' "$RC" > "$EVIDENCE/configuration-gate.exit-code"

if (( RC != 0 )); then
    exit "$RC"
fi

printf '\nPASS: Infrastructure CI pipeline\n'
