# Phase 14 — Continuous Integration and Release Verification

## Scope

Phase 14 introduces automated continuous integration,
security validation and controlled release verification.

The operational ConnectBridge deployment remains local.
GitHub Actions is used for CI verification, not deployment.

Baseline commit:

`72f6728276bf7f2d6690e20a841e043949ddb1ba`

## Assignment A — Continuous Integration

Status: Locally verified; hosted execution pending publication.

Verification date: 2026-12-09.

### Deliverables

| ID | Deliverable | Local status |
|---|---|---|
| 14.1 | GitHub Actions workflow architecture | Complete |
| 14.2 | Java 21 Maven automated build | Complete |
| 14.3 | Automated regression testing | Complete |
| 14.4 | Reports, caching and CI validation | Complete |

### Workflow architecture

The workflow is defined in `.github/workflows/ci.yml`.

It supports pushes to main, pull requests targeting main,
and manual workflow dispatch.

The CI tooling job runs before the Java integration job.
Both use Ubuntu 24.04 hosted runners.

The Java job configures Temurin Java 21 and Maven dependency
caching using the reactor POM files.

The workflow has read-only repository permissions,
immutable action references, disabled checkout credential
persistence, bounded execution time and cancellation of
superseded runs.

No deployment job or operational cluster credentials
are configured.

### Implementation files

- `.github/workflows/ci.yml`
- `deployment/docker/compose.ci.yaml`
- `scripts/ci/check-test-dependencies.sh`
- `scripts/ci/generate-fixtures.py`
- `scripts/ci/java-verify.sh`
- `scripts/ci/run-portable-ci.sh`
- `scripts/ci/test_dependency_readiness.py`
- `scripts/ci/test_fixture_generation.py`
- `scripts/ci/test_report_validation.py`
- `scripts/ci/verify-test-reports.py`
- `scripts/ci/wait-for-dependency.py`

### Local execution

Run the following from the repository root with Java 21,
Maven, Python 3, Docker and Docker Compose available:

```bash
bash scripts/ci/run-portable-ci.sh
```

The runner generates independent fixture credentials,
builds isolated dependency images, initializes fresh
PostgreSQL and RabbitMQ volumes, verifies dependency
readiness and executes the Maven clean reactor build.

Only the dedicated CI project is stopped on completion.
Local evidence and fixture volumes are preserved.

The runner requires available loopback ports 55432 and 5678,
at least 3072 MiB of available memory and 5120 MiB of
available disk space.

### Java regression evidence

| Module | Tests passed |
|---|---:|
| HTTP support | 16 |
| CRM | 13 |
| Inventory | 13 |
| Messaging support | 10 |
| Billing | 6 |
| Middleware | 36 |
| Total | 94 |

The reusable portable CI runner completed a fresh local
regression with zero failures, errors or skipped tests.

Ten fresh Surefire XML reports were validated.

The Maven reactor completed in 56.748 seconds.

### Python tooling regression

| Test group | Tests passed |
|---|---:|
| Dependency readiness | 5 |
| Fixture generation | 7 |
| Report validation | 9 |
| Total | 21 |

The complete tooling regression passed in 1.921 seconds.

Combined verified Java and Python tests: 115.

The report validator rejected missing, stale, failed,
errored, skipped, insufficient, malformed and negative-count
test reports.

### Isolated infrastructure

The CI Compose configuration declares two services:

- PostgreSQL with four independent application databases.
- RabbitMQ with three users, three durable exchanges
  and ten durable quorum queues.

Each service has a 512 MiB memory limit.

Twelve independent randomly generated fixture credentials
are used for each execution.

Fixture directories have mode 0700, environment files
have mode 0600 and broker definitions have mode 0444
inside the protected fixture directory.

The portable runner does not require historical Phase 8
credentials or previously initialized application volumes.

### Failure handling

A simulated Docker configuration failure returned exit
code 42.

The runner propagated the nonzero exit code, registered
the GitHub evidence output, recorded failure evidence
and did not report successful verification.

All twelve generated passwords were registered through
GitHub masking directives during the simulation.

This verifies directive registration, not actual hosted
GitHub log redaction.

### Artifact publication

The workflow permits publication of only:

- test-summary.json
- fixture-summary.json
- final-exit-code.txt

The three successful local artifact files totaled 950 bytes.
No generated plaintext fixture credentials were detected
in those files.

Raw Maven logs, Surefire XML reports, generated environment
files and RabbitMQ definitions are not selected for upload.

Artifact retention is configured for seven days.

### Static validation

- Actionlint 1.7.12: exit code 0.
- ShellCheck 0.12.0: exit code 0.
- Shell syntax: all three scripts passed.
- Python syntax: passed.
- Source whitespace: all eleven files passed.
- Targeted Trivy secret scan: zero reported findings.
- Source SHA-256 integrity: eleven files recorded.

The final ShellCheck correction added a narrowly scoped
source annotation for the dynamically generated environment
file. The correction was verified to contain comments only.

The targeted secret scan preceded this comment-only change.
Comprehensive scanner coverage is deferred to Assignment B.

The lint tools were downloaded from their official GitHub
release repositories and checked against published archive
SHA-256 digests. No system package installation was required.

### Local evidence references

Evidence is retained in ignored local directories:

- `logs/phase14/assignment-a-portable-9QIW6bNq`
- `logs/phase14/portable-ci-yunEoN3N`
- `logs/phase14/assignment-a-workflow-final-h8MMyHwf`
- `logs/phase14/assignment-a-final-P7JUusF7`
- `logs/phase14/assignment-a-final-P7JUusF7/source-validation-tNbjoGwN`
- `logs/phase14/assignment-a-lint-81gQ0RTy`
- `logs/phase14/assignment-a-lint-final-lMWBw3mc`

Private credentials, raw logs and local binary tools
must not be committed or published.

### Outstanding limitations

The following are not yet verified:

- Actual GitHub-hosted workflow execution.
- Hosted Maven cache restoration.
- Hosted artifact upload and retention.
- Actual GitHub log credential redaction.
- Comprehensive action dependency security review.
- Comprehensive per-file secret scanner coverage.
- Byte-for-byte reproducibility of fresh dependency images.

The PostgreSQL image recipe includes a package upgrade,
which can require network access and produce different
image bytes over time.

The successful Java regression preceded runner hardening.
The hardening was subsequently verified through targeted
failure simulation and static analysis.

Assignment A establishes local CI functional readiness.
It does not establish successful hosted execution or
production deployment readiness.

## Assignment B — Automated Security Validation

Status: Pending implementation.

- 14.5: Automated Trivy source and dependency scanning.
- 14.6: Terraform and Ansible validation.
- 14.7: Helm and Kubernetes manifest validation.
- 14.8: Security policy gate and Prometheus rule validation.

Existing security exceptions remain subject to their
original scope, review dates and expiry dates.
No exception is automatically extended.

## Assignment C — Controlled Release Verification

Status: Pending implementation.

- 14.9: Controlled build and release workflow.
- 14.10: Permissions and supply-chain controls.
- 14.11: Successful and intentionally failing pipeline runs.
- 14.12: Final documentation and acceptance.
