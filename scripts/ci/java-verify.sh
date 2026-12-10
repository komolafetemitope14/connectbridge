#!/usr/bin/env bash
set -euo pipefail

# ConnectBridge portable Java CI verification.

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$REPO_ROOT"

umask 077

if [[ ! -f services/pom.xml ]]; then
    printf 'ERROR: Maven reactor not found.\n' >&2
    exit 1
fi

if [[ -n "${JAVA_HOME:-}" ]]; then
    export PATH="$JAVA_HOME/bin:$PATH"
fi

for tool in java python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        printf 'ERROR: Required tool unavailable: %s\n' "$tool" >&2
        exit 1
    fi
done

JAVA_SPEC="$(
    java -XshowSettings:properties -version 2>&1 |
        awk -F ' = ' \
        '$1 ~ /java\.specification\.version$/ {print $2}'
)"

if [[ "$JAVA_SPEC" != "21" ]]; then
    printf 'ERROR: Java 21 required; detected %s.\n' "$JAVA_SPEC" >&2
    exit 1
fi

if [[ -x "$REPO_ROOT/mvnw" ]]; then
    MAVEN=("$REPO_ROOT/mvnw")
elif command -v mvn >/dev/null 2>&1; then
    MAVEN=(mvn)
else
    printf 'ERROR: Maven unavailable.\n' >&2
    exit 1
fi

printf '\n=== ConnectBridge Java CI verification ===\n'
printf 'Started: %s\n' "$(date -u +%FT%TZ)"

java -version
"${MAVEN[@]}" --version

export MAVEN_OPTS="${MAVEN_OPTS:--Xmx512m}"
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:--Xmx512m}"

printf '\n=== Dependency preflight ===\n'

bash "$REPO_ROOT/scripts/ci/check-test-dependencies.sh"

EVIDENCE_DIR="${CB_CI_EVIDENCE_DIR:-}"

if [[ -z "$EVIDENCE_DIR" ]]; then
    mkdir -p "$REPO_ROOT/logs/phase14"
    EVIDENCE_DIR="$(mktemp -d "$REPO_ROOT/logs/phase14/java-ci-XXXXXXXX")"
fi

mkdir -p "$EVIDENCE_DIR"

for file in start-ns.txt maven.log test-summary.json; do
    if [[ -e "$EVIDENCE_DIR/$file" || -L "$EVIDENCE_DIR/$file" ]]; then
        printf 'ERROR: Evidence file already exists: %s\n' "$file" >&2
        exit 1
    fi
done

START_NS="$(python3 -c 'import time; print(time.time_ns())')"

printf '%s\n' "$START_NS" > "$EVIDENCE_DIR/start-ns.txt"

printf '\n=== Maven clean reactor verification ===\n'

"${MAVEN[@]}" \
    --file "$REPO_ROOT/services/pom.xml" \
    --batch-mode \
    --no-transfer-progress \
    --errors \
    -T 1 \
    -DskipTests=false \
    -Dmaven.test.skip=false \
    clean verify > "$EVIDENCE_DIR/maven.log" 2>&1

printf '\n=== Maven reactor summary ===\n'

grep -E '^\[INFO\] (Tests run:|BUILD SUCCESS|Total time:|ConnectBridge)' \
    "$EVIDENCE_DIR/maven.log"

printf '\n=== Fresh regression evidence ===\n'

python3 "$REPO_ROOT/scripts/ci/verify-test-reports.py" \
    --since-ns "$START_NS" \
    --output "$EVIDENCE_DIR/test-summary.json"

printf '\n=== Java CI verification passed ===\n'
printf 'Completed: %s\n' "$(date -u +%FT%TZ)"
printf 'Evidence: %s\n' "$EVIDENCE_DIR"
