#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

test "$#" -eq 1

RENDER="$(realpath "$1")"

case "$RENDER" in
    "$ROOT"/logs/phase14/ci-helm-*) ;;
    *) exit 2 ;;
esac

test "$(cat "$RENDER/final-exit-code.txt")" = 0
test -s "$RENDER/helm-summary.json"

KCFG="$ROOT/data/runtime/config/kubeconfig.yaml"

test -f "$KCFG"

K=(
    kubectl
    --kubeconfig "$KCFG"
    --context kind-connectbridge
    --request-timeout=30s
)

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-kubernetes-api-XXXXXXXX")"

git check-ignore -q "$EVIDENCE"

finish() {
    local rc=$?
    trap - EXIT

    printf '%s\n' "$rc" > "$EVIDENCE/final-exit-code.txt"
    printf 'Kubernetes API validation exit code: %s\n' "$rc"
    printf 'Evidence: %s\n' "$EVIDENCE"

    exit "$rc"
}

trap finish EXIT

printf 'Evidence: %s\n' "$EVIDENCE"
printf '%s\n' "$RENDER" > "$EVIDENCE/render-source.txt"

"${K[@]}" version -o json \
    > "$EVIDENCE/kubernetes-version.json"

printf 'profile\townership\tstrict_api\n' \
    > "$EVIDENCE/validation-summary.tsv"


printf '\n=== Rendered namespace preflight ===\n'

python3 - "$RENDER" "$EVIDENCE" <<'NAMESPACE_PYTHON'
import json
import sys
from pathlib import Path

import yaml

render = Path(sys.argv[1])
evidence = Path(sys.argv[2])

profiles = (
    "data", "identity", "messaging", "app",
    "gateway", "observability", "metrics",
)

allowed = {
    f"connectbridge-{profile}"
    for profile in profiles
}

allowed_kinds = {
    ("v1", "ConfigMap"),
    ("v1", "Service"),
    ("v1", "ServiceAccount"),
    ("v1", "PersistentVolumeClaim"),
    ("apps/v1", "Deployment"),
    ("networking.k8s.io/v1", "NetworkPolicy"),
    ("rbac.authorization.k8s.io/v1", "Role"),
    ("rbac.authorization.k8s.io/v1", "RoleBinding"),
}

inventory = []
identities = set()

for profile in profiles:
    path = render / f"connectbridge-{profile}.yaml"
    count = 0

    for obj in yaml.safe_load_all(path.read_text()):
        if obj is None:
            continue

        if not isinstance(obj, dict):
            raise SystemExit(f"Invalid document: {path}")

        metadata = obj.get("metadata", {})
        namespace = metadata.get("namespace")
        name = metadata.get("name")
        kind = obj.get("kind")
        api = obj.get("apiVersion")

        if not all(
            isinstance(v, str) and v
            for v in (api, kind, name, namespace)
        ):
            raise SystemExit("Invalid resource identity")

        if namespace not in allowed:
            raise SystemExit(
                f"Unexpected namespace: {namespace}"
            )

        if (api, kind) not in allowed_kinds:
            raise SystemExit(
                f"Unexpected resource kind: {api}/{kind}"
            )

        identity = (api, kind, namespace, name)

        if identity in identities:
            raise SystemExit(
                f"Duplicate resource: {identity}"
            )

        identities.add(identity)

        inventory.append({
            "profile": profile,
            "apiVersion": api,
            "kind": kind,
            "namespace": namespace,
            "name": name,
        })

        count += 1

    if count == 0:
        raise SystemExit(f"Empty release: {profile}")

    print(f"PASS: {profile}: {count} resources")

(evidence / "namespace-inventory.json").write_text(
    json.dumps(inventory, indent=2) + "\n"
)

namespaces = sorted({
    row["namespace"] for row in inventory
})

(evidence / "required-namespaces.txt").write_text(
    "\n".join(namespaces) + "\n"
)

print(f"Total resources: {len(inventory)}")
print("PASS: Rendered namespace preflight")
NAMESPACE_PYTHON

printf '\n=== Required namespace availability ===\n'

while IFS= read -r namespace; do
    timeout 120s "${K[@]}" \
        get namespace "$namespace" -o name
done < "$EVIDENCE/required-namespaces.txt"

CONFLICTS=0
FAILURES=0

for profile in \
    data identity messaging app gateway observability metrics
do
    MANIFEST="$RENDER/connectbridge-$profile.yaml"

    test -s "$MANIFEST"

    sha256sum "$MANIFEST" \
        >> "$EVIDENCE/manifest-sha256.txt"

    printf '\n=== Kubernetes API validation: %s ===\n' "$profile"


    APPLY=(
        "${K[@]}"
        apply
        --server-side
        --dry-run=server
        --validate=strict
        --field-manager=connectbridge-ci-validation
        -f "$MANIFEST"
        -o name
    )

    if timeout 180s "${APPLY[@]}" \
        > "$EVIDENCE/$profile-ownership.log" 2>&1
    then
        test -s "$EVIDENCE/$profile-ownership.log"

        printf '0\n' > "$EVIDENCE/$profile-ownership-exit-code.txt"
        printf '0\n' > "$EVIDENCE/$profile-api-exit-code.txt"

        printf '%s\tCOMPATIBLE\tPASS\n' "$profile" \
            >> "$EVIDENCE/validation-summary.tsv"

        printf 'PASS: %s ownership compatibility\n' "$profile"
        printf 'PASS: %s strict API validation\n' "$profile"

        continue
    else
        rc=$?
        printf '%s\n' "$rc" \
            > "$EVIDENCE/$profile-ownership-exit-code.txt"
    fi

    # Only the recognised SSA conflict diagnostic is eligible
    # for a second, non-persisting validation attempt.
    if test "$rc" -ne 1 || ! python3 - \
        "$EVIDENCE/$profile-ownership.log" <<'PY'
import re
import sys
from pathlib import Path

SINGLE = re.compile(
    r'^Apply failed with 1 conflict: '
    r'conflict with "[^"]+": \..+$'
)

MULTIPLE = re.compile(
    r'^Apply failed with ([2-9]|[1-9][0-9]+) conflicts: '
    r'conflicts with "[^"]+":$'
)

RESOURCE = re.compile(
    r'^[a-z0-9][a-z0-9.-]*/[a-z0-9][a-z0-9.-]*$'
)

FIELD = re.compile(r'^- \.[^\r\n]+$')

GUIDANCE = (
    "Please review the fields above--they currently have other managers. Here",
    "are the ways you can resolve this warning:",
    "* If you intend to manage all of these fields, please re-run the apply",
    "  command with the `--force-conflicts` flag.",
    "* If you do not intend to manage all of the fields, please edit your",
    "  manifest to remove references to the fields that should keep their",
    "  current managers.",
    "* You may co-own fields by updating your manifest to match the existing",
    "  value; in this case, you'll become the manager if the other manager(s)",
    "  stop managing the field (remove it from their configuration).",
    "See https://kubernetes.io/docs/reference/using-api/server-side-apply/#conflicts",
)


def classify(text):
    lines = [
        line for line in text.splitlines()
        if line.strip()
    ]

    index = 0
    conflicts = 0

    while index < len(lines):
        line = lines[index]

        if RESOURCE.fullmatch(line):
            index += 1
            continue

        if SINGLE.fullmatch(line):
            conflicts += 1
            index += 1

        else:
            match = MULTIPLE.fullmatch(line)

            if not match:
                return False

            expected = int(match.group(1))
            index += 1

            fields = lines[index:index + expected]

            if len(fields) != expected:
                return False

            if not all(FIELD.fullmatch(f) for f in fields):
                return False

            conflicts += expected
            index += expected

        end = index + len(GUIDANCE)

        if tuple(lines[index:end]) != GUIDANCE:
            return False

        index = end

    return conflicts > 0


if __name__ == "__main__":
    text = Path(sys.argv[1]).read_text()
    raise SystemExit(0 if classify(text) else 1)
PY
    then
        printf '%s\tERROR\tFAIL\n' "$profile" \
            >> "$EVIDENCE/validation-summary.tsv"

        printf 'NOT_RUN\n' \
            > "$EVIDENCE/$profile-api-exit-code.txt"

        printf 'FAIL: %s unexpected validation error\n' "$profile"
        cat "$EVIDENCE/$profile-ownership.log"

        FAILURES=$((FAILURES + 1))
        continue
    fi

    CONFLICTS=$((CONFLICTS + 1))

    printf 'NOTICE: %s SSA ownership conflict detected\n' "$profile"
    cat "$EVIDENCE/$profile-ownership.log"

    # The original APPLY array always contains --dry-run=server.
    # Forced conflict resolution is used only for API acceptance
    # testing and never for an actual resource update.
    if timeout 180s "${APPLY[@]}" --force-conflicts \
        > "$EVIDENCE/$profile-api.log" 2>&1
    then
        test -s "$EVIDENCE/$profile-api.log"

        printf '0\n' > "$EVIDENCE/$profile-api-exit-code.txt"

        printf '%s\tCONFLICT\tPASS\n' "$profile" \
            >> "$EVIDENCE/validation-summary.tsv"

        printf 'PASS: %s strict API validation\n' "$profile"
        printf 'NOTICE: Ownership conflict remains unresolved\n'
    else
        rc=$?

        printf '%s\n' "$rc" \
            > "$EVIDENCE/$profile-api-exit-code.txt"

        printf '%s\tCONFLICT\tFAIL\n' "$profile" \
            >> "$EVIDENCE/validation-summary.tsv"

        printf 'FAIL: %s strict API validation\n' "$profile"
        cat "$EVIDENCE/$profile-api.log"

        FAILURES=$((FAILURES + 1))
    fi
done

printf '\n=== Kubernetes API validation summary ===\n'

cat "$EVIDENCE/validation-summary.tsv"

printf '%s\n' "$CONFLICTS" > "$EVIDENCE/conflict-count.txt"
printf '%s\n' "$FAILURES" > "$EVIDENCE/failure-count.txt"

printf 'Profiles with ownership conflicts: %s\n' "$CONFLICTS"
printf 'Profiles with validation failures: %s\n' "$FAILURES"

if test "$FAILURES" -ne 0; then
    printf 'FAIL: Kubernetes API validation incomplete\n'
    exit 1
fi

printf '\nPASS: All seven Kubernetes releases passed strict API validation\n'

if test "$CONFLICTS" -ne 0; then
    printf 'Ownership compatibility: CONFLICTS PRESENT\n'
else
    printf 'Ownership compatibility: PASS\n'
fi

printf 'Deployment reconciliation: NOT VERIFIED\n'
