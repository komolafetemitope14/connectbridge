#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in helm python3 git timeout; do
    command -v "$tool" >/dev/null
done

python3 -c 'import yaml'

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-prometheus-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Validation exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

printf 'Evidence: %s\n' "$EVIDENCE"

printf '\n=== Render metrics configuration ===\n'

timeout 90s helm template \
    connectbridge-metrics \
    deployment/helm/connectbridge-metrics \
    --namespace connectbridge-metrics \
    --kube-version 1.37.0 \
    -f observability/metrics-values.yaml \
    > "$EVIDENCE/metrics.yaml" \
    2> "$EVIDENCE/render.log"

python3 - "$EVIDENCE" <<'PY'
import json
import sys
from pathlib import Path

import yaml

root = Path(sys.argv[1])

documents = [
    doc for doc in yaml.safe_load_all(
        (root / "metrics.yaml").read_text()
    )
    if doc
]

matches = [
    doc for doc in documents
    if doc["kind"] == "ConfigMap"
    and doc["metadata"]["name"] == "prometheus-config"
]

assert len(matches) == 1

data = matches[0]["data"]

config = yaml.safe_load(data["prometheus.yml"])
rules = yaml.safe_load(data["alerts.yaml"])

expected = {
    "prometheus", "crm", "inventory", "billing",
    "middleware", "kong", "rabbitmq", "keycloak",
    "postgresql", "identity-db",
}

jobs = [item["job_name"] for item in config["scrape_configs"]]

assert len(jobs) == 10
assert set(jobs) == expected

assert config["rule_files"] == [
    "/etc/connectbridge/alerts.yaml"
]

alerts = [
    rule["alert"]
    for group in rules["groups"]
    for rule in group["rules"]
    if "alert" in rule
]

assert len(alerts) == 9
assert len(set(alerts)) == 9

canonical = Path(
    "deployment/helm/connectbridge-metrics/files/alerts.yaml"
)

assert yaml.safe_load(canonical.read_text()) == rules

(root / "prometheus.yml").write_text(
    data["prometheus.yml"] + "\n"
)

(root / "alerts.yaml").write_text(
    data["alerts.yaml"] + "\n"
)

tests = yaml.safe_load(
    Path("observability/alert-rules.test.yaml").read_text()
)

summary = {
    "scrape_jobs": len(jobs),
    "alert_rules": len(alerts),
    "test_scenarios": len(tests["tests"]),
    "alert_assertions": sum(
        len(test.get("alert_rule_test", []))
        for test in tests["tests"]
    ),
    "expression_assertions": sum(
        len(test.get("promql_expr_test", []))
        for test in tests["tests"]
    ),
}

summary["total_assertions"] = (
    summary["alert_assertions"]
    + summary["expression_assertions"]
)

print(json.dumps(summary, indent=2))

assert summary["test_scenarios"] >= 9
assert summary["total_assertions"] >= 37

(root / "prometheus-summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
print("PASS: Rendered configuration and rule inventory")
PY

if command -v promtool >/dev/null; then
    printf '\n=== Native promtool validation ===\n'

    promtool --version

    python3 - "$EVIDENCE" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])

source = (root / "prometheus.yml").read_text()

(root / "prometheus-native.yml").write_text(
    source.replace(
        "/etc/connectbridge/alerts.yaml",
        str(root / "alerts.yaml"),
    )
)
PY

    timeout 90s promtool check config \
        "$EVIDENCE/prometheus-native.yml"

    timeout 90s promtool check rules \
        "$EVIDENCE/alerts.yaml"

    timeout 120s promtool test rules \
        observability/alert-rules.test.yaml

else
    printf '\n=== Isolated container promtool validation ===\n'

    command -v docker >/dev/null

    IMAGE="connectbridge-local/prometheus:lock-2f8664c364311a09f346e15459da80be4d594afb30b88f810440b7b2aa64df6d"

    docker image inspect "$IMAGE" \
        --format '{{.Id}}' \
        > "$EVIDENCE/promtool-image.txt"

    EXPECTED="sha256:2f8664c364311a09f346e15459da80be4d594afb30b88f810440b7b2aa64df6d"

    test "$(cat "$EVIDENCE/promtool-image.txt")" = "$EXPECTED"

    docker image inspect \
        --platform linux/amd64 \
        "$IMAGE" \
        --format '{{.Descriptor.digest}}' \
        > "$EVIDENCE/promtool-platform.txt"

    EXPECTED_PLATFORM="sha256:e431e2b24188aeb979b6dda923b16ae3eb4746475dde062cc363bbd2061b262e"

    test "$(cat "$EVIDENCE/promtool-platform.txt")" = "$EXPECTED_PLATFORM"

    TOOL=(
        docker run --rm
        --platform linux/amd64
        --pull never
        --network none
        --read-only
        --tmpfs "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777"
        --cap-drop ALL
        --security-opt no-new-privileges:true
        --memory 256m
        --cpus 1
        --pids-limit 64
        --user "$(id -u):$(id -g)"
        --entrypoint /bin/promtool
        --mount "type=bind,src=$EVIDENCE,dst=/etc/connectbridge,readonly"
        --mount "type=bind,src=$ROOT/observability,dst=/workspace/observability,readonly"
        --mount "type=bind,src=$ROOT/deployment/helm/connectbridge-metrics/files,dst=/workspace/deployment/helm/connectbridge-metrics/files,readonly"
        --workdir /workspace/observability
        "$IMAGE"
    )

    timeout 60s "${TOOL[@]}" --version

    timeout 90s "${TOOL[@]}" check config \
        /etc/connectbridge/prometheus.yml

    timeout 90s "${TOOL[@]}" check rules \
        /etc/connectbridge/alerts.yaml

    timeout 120s "${TOOL[@]}" test rules \
        alert-rules.test.yaml
fi

printf '\nPASS: Prometheus validation complete\n'
