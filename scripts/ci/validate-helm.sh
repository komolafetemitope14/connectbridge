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

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-helm-XXXXXXXX")"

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

helm version --short > "$EVIDENCE/helm-version.txt"
python3 scripts/ci/helm_evidence.py capture "$EVIDENCE"

CHART="$ROOT/deployment/helm/connectbridge"
OBS="$ROOT/deployment/helm/connectbridge-observability"
METRICS="$ROOT/deployment/helm/connectbridge-metrics"

validate_release() {
    local name="$1"
    local chart="$2"
    local namespace="$3"

    shift 3

    printf '\n=== Validating %s ===\n' "$name"

    timeout 90s helm lint "$chart" \
        --namespace "$namespace" \
        --strict \
        --kube-version 1.37.0 \
        "$@" \
        > "$EVIDENCE/$name-lint.log" 2>&1

    timeout 90s helm template "$name" "$chart" \
        --namespace "$namespace" \
        --kube-version 1.37.0 \
        "$@" \
        > "$EVIDENCE/$name.yaml" \
        2> "$EVIDENCE/$name-render.log"

    test -s "$EVIDENCE/$name.yaml"

    printf 'PASS: %s lint and render\n' "$name"
}

for profile in data identity messaging app gateway; do
    validate_release \
        "connectbridge-$profile" \
        "$CHART" \
        "connectbridge-$profile" \
        --set "profile=$profile"
done

validate_release \
    connectbridge-observability \
    "$OBS" \
    connectbridge-observability \
    --set-string kubernetesAPI.serviceIP=10.96.0.1 \
    --set-string kubernetesAPI.endpointIP=192.0.2.10

validate_release \
    connectbridge-metrics \
    "$METRICS" \
    connectbridge-metrics \
    -f "$ROOT/observability/metrics-values.yaml"

printf '\n=== Existing configuration contract ===\n'

timeout 180s python3 deployment/helm/verify-config.py \
    > "$EVIDENCE/config-contract.log" 2>&1

cat "$EVIDENCE/config-contract.log"

printf '\n=== Rendered manifest validation ===\n'

python3 - "$EVIDENCE" <<'PY'
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

root = Path(sys.argv[1])
files = sorted(root.glob("connectbridge-*.yaml"))

if len(files) != 7:
    raise SystemExit("Expected seven rendered releases")

identities = set()
summary = {}

for path in files:
    documents = [
        item
        for item in yaml.safe_load_all(path.read_text())
        if item is not None
    ]

    if not documents:
        raise SystemExit(f"Empty manifest: {path.name}")

    kinds = Counter()

    for document in documents:
        if not isinstance(document, dict):
            raise SystemExit(f"Invalid document: {path.name}")

        api = document.get("apiVersion")
        kind = document.get("kind")
        metadata = document.get("metadata")

        if not isinstance(metadata, dict):
            raise SystemExit(f"Invalid metadata: {path.name}")

        name = metadata.get("name")
        namespace = metadata.get("namespace", "")

        if not all(
            isinstance(value, str) and value
            for value in (api, kind, name)
        ):
            raise SystemExit(f"Missing resource identity: {path.name}")

        if kind == "Secret":
            raise SystemExit(f"Unexpected rendered Secret: {path.name}")

        identity = (api, kind, namespace, name)

        if identity in identities:
            raise SystemExit(f"Duplicate resource: {identity}")

        identities.add(identity)
        kinds[kind] += 1

    summary[path.stem] = {
        "resources": len(documents),
        "kinds": dict(sorted(kinds.items())),
    }

    print(f"PASS: {path.stem}: {len(documents)} resources")

result = {
    "releases": len(files),
    "resources": len(identities),
    "rendered_secrets": 0,
    "duplicate_identities": 0,
    "release_summary": summary,
}

(root / "helm-summary.json").write_text(
    json.dumps(result, indent=2) + "\n"
)

print(f"Total releases: {len(files)}")
print(f"Total resources: {len(identities)}")
print("PASS: Manifest structural validation")
PY

python3 scripts/ci/helm_evidence.py finalize "$EVIDENCE"

printf '\nPASS: Helm validation complete\n'
