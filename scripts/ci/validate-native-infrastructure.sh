#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd "$ROOT"

umask 077

for tool in terraform ansible-playbook git timeout; do
    command -v "$tool" >/dev/null
done

mkdir -p logs/phase14

EVIDENCE="$(mktemp -d "$ROOT/logs/phase14/ci-native-infra-XXXXXXXX")"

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

export TF_IN_AUTOMATION=1
export TF_INPUT=0

unset TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_validate

terraform version > "$EVIDENCE/terraform-version.txt"
ansible-playbook --version > "$EVIDENCE/ansible-version.txt"

TF_WORK="$EVIDENCE/terraform"

mkdir -p "$TF_WORK"

for file in infrastructure/terraform/*.tf; do
    test -f "$file"
    test ! -L "$file"
    cp -- "$file" "$TF_WORK/"
done

if git ls-files --error-unmatch \
    infrastructure/terraform/.terraform.lock.hcl \
    >/dev/null 2>&1; then

    cp infrastructure/terraform/.terraform.lock.hcl \
        "$TF_WORK/"

    LOCK_ARGS=(-lockfile=readonly)
else
    LOCK_ARGS=()
fi

export TF_DATA_DIR="$EVIDENCE/terraform-data"

export TF_PLUGIN_CACHE_DIR="$ROOT/logs/phase14/terraform-plugin-cache"

mkdir -p "$TF_PLUGIN_CACHE_DIR"

git check-ignore -q "$TF_PLUGIN_CACHE_DIR"

unset TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE

printf '\n=== Terraform formatting ===\n'

timeout 60s terraform -chdir="$TF_WORK" \
    fmt -check -diff \
    > "$EVIDENCE/terraform-format.log" 2>&1

printf 'PASS: Terraform formatting\n'

printf '\n=== Isolated Terraform initialization ===\n'

timeout 300s terraform -chdir="$TF_WORK" \
    init \
    -backend=false \
    -input=false \
    -no-color \
    "${LOCK_ARGS[@]}" \
    > "$EVIDENCE/terraform-init.log" 2>&1

printf 'PASS: Terraform initialization\n'

printf '\n=== Terraform native validation ===\n'

timeout 120s terraform -chdir="$TF_WORK" \
    validate -json \
    > "$EVIDENCE/terraform-validation.json" \
    2> "$EVIDENCE/terraform-validation.log"

printf 'PASS: Terraform native validation\n'

printf '\n=== Ansible syntax validation ===\n'

export ANSIBLE_CONFIG="$ROOT/infrastructure/ansible/ansible.cfg"
export ANSIBLE_LOCAL_TEMP="$EVIDENCE/ansible-temp"

mkdir -p "$ANSIBLE_LOCAL_TEMP"

cd "$ROOT/infrastructure/ansible"

for playbook in preflight configure site; do
    timeout 90s ansible-playbook \
        --syntax-check \
        "playbooks/$playbook.yml" \
        > "$EVIDENCE/ansible-$playbook.log" 2>&1

    printf 'PASS: Ansible %s syntax\n' "$playbook"
done

printf '\nPASS: Native infrastructure validation complete\n'
