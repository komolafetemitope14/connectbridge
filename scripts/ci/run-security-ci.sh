#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in python3 git trivy java mvn timeout; do
    command -v "$tool" >/dev/null
done

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-security-pipeline-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"

    printf 'Security pipeline exit code: %s\n' "$rc"
    printf 'Security pipeline evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

git rev-parse HEAD > "$EVIDENCE/baseline-commit.txt"

java -version > "$EVIDENCE/java-version.txt" 2>&1

grep -Eq 'version "21([.]|")' \
    "$EVIDENCE/java-version.txt"

export MAVEN_OPTS="-Xmx512m"
export GOMAXPROCS=2
export GOMEMLIMIT=768MiB

run_assessment() {
    local mode="$1"
    local log="$EVIDENCE/$mode-execution.log"
    local directory
    local run_id

    bash scripts/ci/assess-security.sh "$mode" \
        2>&1 | tee "$log" >&2 || return "$?"

    directory="$(sed -n 's/^Security evidence: //p' \
        "$log" | tail -n 1)" || return 2

    test -n "$directory" || return 2
    test -d "$directory" || return 2
    test ! -L "$directory" || return 2

    case "$directory" in
        "$ROOT"/logs/phase14/ci-security-*) ;;
        *) return 2 ;;
    esac

    test "$(cat "$directory/final-exit-code.txt")" = 0 || return 2
    test "$(cat "$directory/scope.txt")" = "$mode" || return 2

    run_id="$(cat "$directory/run-id.txt")" || return 2

    [[ "$run_id" =~ ^[a-zA-Z0-9_-]+$ ]] || return 2

    test -d "$directory/assessment/$run_id" || return 2

    printf '%s\n' "$directory/assessment/$run_id"
}

printf '\n=== Fresh source assessment ===\n'

SOURCE_RUN="$(run_assessment source)" || exit "$?"

printf '%s\n' "$SOURCE_RUN" \
    > "$EVIDENCE/source-evidence.txt"

printf '\n=== Fresh Java assessment ===\n'

JAVA_RUN="$(run_assessment java)" || exit "$?"

printf '%s\n' "$JAVA_RUN" \
    > "$EVIDENCE/java-evidence.txt"

printf '\n=== Enforce portable security policy ===\n'

python3 scripts/ci/security-gate.py \
    --source "$SOURCE_RUN" \
    --java "$JAVA_RUN" \
    --output "$EVIDENCE/gate-summary.json"

printf '\nPASS: Portable security pipeline\n'
