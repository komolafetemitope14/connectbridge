# ConnectBridge - Ansible Configuration Automation

## Overview

Ansible provides infrastructure validation and configuration
management for ConnectBridge, a secure enterprise middleware
and API integration platform.

The implementation operates locally without cloud infrastructure
and complements the Docker resources provisioned by Terraform.

## Objectives

- Automate infrastructure readiness validation.
- Implement reusable Ansible roles.
- Centralize environment configuration.
- Generate configuration using Jinja templates.
- Enforce filesystem permissions.
- Demonstrate idempotency.
- Detect and correct configuration drift.
- Implement automated regression testing.

## Technology Stack

| Technology | Verified Version |
|---|---|
| Ansible Core | 2.20.1 |
| Python | 3.14.4 |
| Jinja | 3.1.6 |
| PyYAML | 6.0.3 |
| Terraform | 1.17.2 |
| Docker Engine | 29.10.1 |
| Operating System | Ubuntu 26.04 |

Only built-in Ansible modules are required.

## Architecture

```mermaid
flowchart TD
    A[Terraform] --> B[Docker Network]
    A --> C[Docker Volume]
    D[Ansible Inventory] --> E[Ansible Playbooks]
    F[Configuration Variables] --> E
    E --> G[Host Validation]
    E --> H[Docker Validation]
    E --> I[Project Configuration]
    H --> B
    H --> C
    I --> J[Jinja Template]
    J --> K[Runtime Configuration]
    I --> L[Runtime Directories]
    M[Regression Tests] --> E
```

Terraform owns the Docker network and volume lifecycle.
Ansible validates these resources and manages project configuration.

## Directory Structure

```text
infrastructure/ansible/
├── README.md
├── ansible.cfg
├── inventories/
│   └── local/
│       ├── hosts.yml
│       └── group_vars/
│           └── all.yml
├── playbooks/
│   ├── preflight.yml
│   ├── site.yml
│   └── configure.yml
├── roles/
│   ├── host_validation/
│   │   └── tasks/main.yml
│   ├── docker_validation/
│   │   └── tasks/main.yml
│   └── project_configuration/
│       ├── defaults/main.yml
│       ├── tasks/main.yml
│       └── templates/runtime.yml.j2
└── tests/
    └── test-preflight.sh
```

## Component Responsibilities

| Component | Responsibility |
|---|---|
| ansible.cfg | Project-specific Ansible settings |
| hosts.yml | Local inventory |
| all.yml | Shared configuration variables |
| preflight.yml | Original standalone validation |
| site.yml | Role-based infrastructure validation |
| configure.yml | Validation and configuration management |
| host_validation | Host resource validation |
| docker_validation | Docker infrastructure validation |
| project_configuration | Runtime configuration management |
| runtime.yml.j2 | Dynamic configuration template |
| test-preflight.sh | Automated regression testing |

The original preflight playbook is retained for educational
comparison. The site playbook remains validation-only.

## Prerequisites

- Ansible and Python installed.
- Docker Engine installed and running.
- Current user authorized to communicate with Docker.
- Local infrastructure provisioned using Terraform.

Execute the following commands from infrastructure/ansible.

```bash
ansible --version
docker --version
systemctl is-active docker
docker context show
```

## Inventory and Connectivity

The inventory uses localhost within the connectbridge_local
group, with a local connection and /usr/bin/python3.

Privilege escalation is disabled by default.

```bash
ansible-inventory --graph
ansible-inventory --host localhost
ansible connectbridge_local -m ansible.builtin.ping
```

The Ansible ping module verifies connectivity and Python
execution rather than ICMP connectivity.

## Infrastructure Requirements

| Requirement | Configured Value |
|---|---|
| Operating system | Ubuntu |
| Minimum logical CPUs | 4 |
| Minimum total memory | 8192 MiB |
| Minimum available root filesystem space | 30 GiB |
| Docker service | docker |
| Docker context | default |
| Docker network | connectbridge-dev |
| Network driver | bridge |
| Docker volume | connectbridge-dev-data |
| Volume driver | local |

These are preliminary development thresholds, not validated
production capacity requirements.

## Configuration Variables

Shared variables are defined in inventories/local/group_vars/all.yml.

| Variable | Value |
|---|---|
| project_name | connectbridge |
| project_environment | dev |
| supported_distribution | Ubuntu |
| minimum_cpu_cores | 4 |
| minimum_total_memory_mb | 8192 |
| minimum_available_disk_gb | 30 |
| docker_service_name | docker |
| docker_expected_context | default |
| docker_network_name | Derived from project and environment |
| docker_volume_name | Derived from project and environment |
| docker_network_driver | bridge |
| docker_volume_driver | local |

The disk threshold is interpreted in GiB despite the variable name.

Project configuration defaults are defined in
roles/project_configuration/defaults/main.yml.

## Host Validation

The host validation role checks the operating system,
logical CPU count, total memory and available root
filesystem capacity.

Read-only command tasks use changed_when: false.

## Docker Validation

The Docker validation role checks service availability,
daemon connectivity, context, resource existence, drivers
and expected ownership labels.

| Label | Expected Value |
|---|---|
| project | connectbridge |
| environment | dev |
| managed-by | terraform |

The role does not create, delete or reconfigure Docker resources.

## Infrastructure Validation

```bash
ansible-playbook playbooks/preflight.yml --syntax-check
ansible-playbook playbooks/site.yml --syntax-check
ansible-playbook playbooks/site.yml --list-hosts
ansible-playbook playbooks/site.yml --list-tasks
ansible-playbook playbooks/site.yml
```

Verified role-based validation result:

```text
localhost : ok=17 changed=0 unreachable=0 failed=0
```

## Configuration Management

The project_configuration role creates runtime directories,
renders configuration using Jinja and validates file metadata.

```text
data/
└── runtime/
    ├── config/
    │   └── runtime.yml
    ├── logs/
    └── reports/
```

Generated runtime resources are excluded from Git.

### Permissions

| Resource | Mode |
|---|---|
| Runtime directories | 0750 |
| Runtime configuration | 0640 |

### Generated Configuration

The runtime configuration contains project information,
Docker resource names, logging level and runtime paths.

The default logging level is INFO.

No credentials or secrets are embedded in the template.

### Execution

```bash
ansible-playbook playbooks/configure.yml --syntax-check
ansible-playbook playbooks/configure.yml
cat ../../data/runtime/config/runtime.yml
stat -c '%a %U %G %n' ../../data/runtime/config/runtime.yml
sha256sum ../../data/runtime/config/runtime.yml
```

## Idempotency and Configuration Drift

| Execution | Successful Tasks | Changed Tasks | Failed Tasks |
|---|---:|---:|---:|
| Initial configuration | 20 | 2 | 0 |
| Repeated execution | 20 | 0 | 0 |
| Configuration drift recovery | 20 | 1 | 0 |
| Post-recovery execution | 20 | 0 | 0 |

Controlled drift was introduced by changing the generated
logging level from INFO to DEBUG and permissions from
0640 to 0600.

Ansible automatically restored the desired configuration:

```bash
ansible-playbook playbooks/configure.yml --diff
```

The recovered file matched the original SHA-256 checksum
and permissions. Subsequent execution reported zero changes.

This demonstrates configuration reconciliation, not
application disaster recovery.

## Automated Regression Testing

```bash
bash -n tests/test-preflight.sh
./tests/test-preflight.sh
```

The script uses temporary extra-variable overrides to
simulate invalid infrastructure requirements.

Persistent inventory variables are not modified.

Expected failures return exit code 2 in the tested scenarios.
The script checks failure messages, exit codes and recap values.

Verified result:

```text
CONNECTBRIDGE ANSIBLE TEST SUMMARY
Total tests: 9
Passed: 9
Failed: 0
All infrastructure validation tests passed.
```

## Infrastructure Validation Tests

| Test ID | Description | Result |
|---|---|---|
| ANS-001 | Supported operating system | PASS |
| ANS-002 | Logical CPU capacity | PASS |
| ANS-003 | Total memory capacity | PASS |
| ANS-004 | Available disk capacity | PASS |
| ANS-005 | Docker service availability | PASS |
| ANS-006 | Docker daemon connectivity | PASS |
| ANS-007 | Docker context validation | PASS |
| ANS-008 | Docker network existence | PASS |
| ANS-009 | Docker volume existence | PASS |
| ANS-010 | Resource drivers and ownership labels | PASS |

## Controlled Failure Tests

| Test ID | Description | Result |
|---|---|---|
| ANS-011 | Unsupported operating system | PASS |
| ANS-012 | Insufficient CPU resources | PASS |
| ANS-013 | Insufficient memory | PASS |
| ANS-014 | Insufficient disk capacity | PASS |
| ANS-015 | Unexpected Docker context | PASS |
| ANS-016 | Missing Docker network | PASS |
| ANS-017 | Missing Docker volume | PASS |
| ANS-018 | Incorrect Docker network driver | PASS |
| ANS-019 | Normal configuration validation | PASS |

## Configuration Management Tests

| Test ID | Description | Result |
|---|---|---|
| ANS-020 | Runtime directory creation | PASS |
| ANS-021 | Jinja configuration generation | PASS |
| ANS-022 | File permission enforcement | PASS |
| ANS-023 | Repeated execution idempotency | PASS |
| ANS-024 | Configuration checksum consistency | PASS |
| ANS-025 | Controlled configuration drift | PASS |
| ANS-026 | Automated drift correction | PASS |
| ANS-027 | Terraform state consistency | PASS |

## Test Summary

| Category | Total | Passed | Outstanding Failures |
|---|---:|---:|---:|
| Infrastructure validation | 10 | 10 | 0 |
| Automated regression testing | 9 | 9 | 0 |
| Configuration management | 8 | 8 | 0 |
| Total | 27 | 27 | 0 |

Pass rate: 100% across the defined test cases.

The results combine manual verification, playbook assertions
and automated regression testing. Only nine cases are
executed by the current regression script.

## Terraform Integration

Terraform manages:

- docker_network.connectbridge
- docker_volume.connectbridge_data

Verify infrastructure consistency:

```bash
(
  cd ../terraform &&
  terraform fmt -check &&
  terraform validate &&
  terraform state list &&
  terraform plan -detailed-exitcode
)
```

Verified result:

```text
No changes. Your infrastructure matches the configuration.
```

Terraform verification exit code: 0.

## Security Considerations

- Privilege escalation is disabled by default.
- SSH host key checking remains enabled.
- Configuration management uses project-local paths by default.
- Runtime directories and files use restrictive permissions.
- Generated runtime configuration is excluded from Git.
- Templates contain no embedded credentials.
- Terraform retains ownership of provisioned resources.
- No cloud infrastructure or cloud credentials are required.

Docker group membership can provide root-equivalent access.

Avoid using --diff with secret-bearing configuration.

## Troubleshooting

| Problem | Diagnostic Command |
|---|---|
| Incorrect Ansible configuration | ansible --version |
| Docker service unavailable | systemctl is-active docker |
| Unexpected Docker context | docker context show |
| Missing Docker network | docker network ls |
| Missing Docker volume | docker volume ls |
| Configuration drift | ansible-playbook playbooks/configure.yml --diff |
| Missing regression script | ls -l tests/test-preflight.sh |

Review Terraform state and plan before applying changes.

## Current Limitations

- Only a local development environment is implemented.
- Host resource thresholds are preliminary.
- Disk validation checks the root filesystem.
- The original preflight duplicates role-based validation.
- Resource labels alone do not prove Terraform state ownership.
- Missing-resource regression tests use basic output matching.
- Docker context checks do not exclude all endpoint overrides.
- Full Ansible check-mode support is not established.
- Runtime configuration is not yet consumed by applications.
- Actual Docker service outage recovery has not been tested.
- Application backup and disaster recovery are not implemented.
- Production readiness has not been established.

## Future Enhancements

- Integrate regression tests into GitHub Actions.
- Expand automated configuration management tests.
- Improve failure-message specificity.
- Improve Ansible check-mode compatibility.
- Extend validation for Kubernetes.
- Integrate application configuration and secret management.

## Final Validation

Validation completed on 29 November 2026.

The implementation demonstrates infrastructure validation,
reusable automation, controlled failure detection,
configuration generation, permission enforcement,
idempotency, configuration drift recovery and Terraform
infrastructure consistency.

## Next Phase

Local Kubernetes cluster deployment using Kind.
