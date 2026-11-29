#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

passed=0
failed=0

run_failure_test() {
    local test_id="$1"
    local description="$2"
    local override="$3"
    local expected_message="$4"
    local output
    local rc=0

    echo
    echo "========================================"
    echo "$test_id - $description"
    echo "========================================"

    output=$(ANSIBLE_NOCOLOR=1 ansible-playbook \
        playbooks/site.yml -e "$override" 2>&1) || rc=$?

    if [[ "$rc" -eq 2 ]] &&
       grep -Fq "$expected_message" <<< "$output" &&
       grep -Eq 'changed=0[[:space:]]+unreachable=0[[:space:]]+failed=1' <<< "$output"; then
        echo "Expected failure detected."
        echo "Exit code: $rc"
        echo "Result: PASSED"
        passed=$((passed + 1))
    else
        echo "Unexpected test result."
        echo "Exit code: $rc"
        echo "$output"
        echo "Result: FAILED"
        failed=$((failed + 1))
    fi
}

run_failure_test \
    "ANS-011" \
    "Unsupported operating system" \
    "supported_distribution=UnsupportedOS" \
    "Unsupported operating system."

run_failure_test \
    "ANS-012" \
    "Insufficient CPU resources" \
    "minimum_cpu_cores=100" \
    "Insufficient logical CPUs."

run_failure_test \
    "ANS-013" \
    "Insufficient memory" \
    "minimum_total_memory_mb=999999" \
    "Insufficient total memory."

run_failure_test \
    "ANS-014" \
    "Insufficient disk capacity" \
    "minimum_available_disk_gb=999999" \
    "Insufficient available disk space."

run_failure_test \
    "ANS-015" \
    "Unexpected Docker context" \
    "docker_expected_context=invalid-context" \
    "Unexpected Docker context."

run_failure_test \
    "ANS-016" \
    "Missing Docker network" \
    "docker_network_name=connectbridge-nonexistent-network" \
    "connectbridge-nonexistent-network"

run_failure_test \
    "ANS-017" \
    "Missing Docker volume" \
    "docker_volume_name=connectbridge-nonexistent-volume" \
    "connectbridge-nonexistent-volume"

run_failure_test \
    "ANS-018" \
    "Incorrect Docker network driver" \
    "docker_network_driver=invalid-driver" \
    "Docker network configuration validation failed."

echo
echo "========================================"
echo "ANS-019 - Normal configuration validation"
echo "========================================"

rc=0
output=$(ANSIBLE_NOCOLOR=1 ansible-playbook \
    playbooks/site.yml 2>&1) || rc=$?

if [[ "$rc" -eq 0 ]] &&
   grep -Fq "ConnectBridge infrastructure validation: PASSED" <<< "$output" &&
   grep -Eq 'changed=0[[:space:]]+unreachable=0[[:space:]]+failed=0' <<< "$output"; then
    echo "Normal infrastructure validation succeeded."
    echo "Result: PASSED"
    passed=$((passed + 1))
else
    echo "$output"
    echo "Result: FAILED"
    failed=$((failed + 1))
fi

echo
echo "========================================"
echo "CONNECTBRIDGE ANSIBLE TEST SUMMARY"
echo "========================================"
echo "Total tests: $((passed + failed))"
echo "Passed: $passed"
echo "Failed: $failed"

if [[ "$failed" -ne 0 ]]; then
    exit 1
fi

echo "All infrastructure validation tests passed."
exit 0
