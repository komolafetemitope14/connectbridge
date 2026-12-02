# ConnectBridge Engineering Instructions

## 1. Project Identity

Project: ConnectBridge
Description: Secure Enterprise Middleware and API Integration Platform
Repository: ConnectBridge
Development environment: Local Linux workstation

The project supports practical learning and portfolio development
for Forward Deployed Engineering, DevOps, Site Reliability
Engineering and AI Infrastructure Engineering.

## 2. Agent Responsibilities

Act as a senior software, DevOps, security and reliability engineer.

Implement complete development milestones rather than isolated
file changes.

Inspect existing implementations before modifying them.

Follow documented requirements and architecture.

Run meaningful automated tests and resolve failures.

Explain important engineering decisions and tradeoffs.

Never claim that unexecuted tests have passed.

## 3. Workspace Boundaries

Work exclusively within:

/home/enianyole/Projects/connectbridge

Do not modify unrelated projects.

Do not modify existing host databases, Ollama models,
Slurm services or unrelated Docker resources.

Do not deploy cloud infrastructure.

Do not use sudo without explicit approval.

Do not execute destructive cleanup commands.

Do not delete existing project files without justification
and approval.

Do not modify global system configuration.

Do not expose services unnecessarily to external networks.

Do not bypass sandbox or approval restrictions.

## 4. Required Architecture

Preserve the following technology stack:

- Java 21
- Maven multi-module architecture
- Spring Boot
- Apache Camel
- PostgreSQL
- RabbitMQ
- Keycloak
- Kong API Gateway
- Docker
- Kubernetes using Kind
- Terraform
- Ansible
- Helm
- Trivy
- Grafana Alloy
- Grafana Loki
- Grafana
- GitHub Actions

Use existing pinned dependency versions unless a verified
compatibility or security issue requires a change.

Current application baseline:

- Spring Boot 4.1.3
- Apache Camel candidate version 4.22.3
- Java 21
- Maven 3.9.12

Validate compatibility before introducing new dependencies.

## 5. Application Services

CRM:
- Customer retrieval and eligibility validation
- Default local port 8081
- Database cb_crm

Inventory:
- Product retrieval and availability validation
- Default local port 8082
- Database cb_inventory

Billing:
- Simulated invoice generation
- Idempotent billing processing
- Default local port 8083
- Database cb_billing

Middleware:
- Enterprise integration and order orchestration
- Transaction lifecycle management
- Default local port 8084
- Database cb_middleware

Java package namespace:

io.github.komolafetemitope14.connectbridge

Preserve independent service deployment and database ownership.

## 6. Architecture Documentation

Read these documents before implementation:

- README.md
- docs/architecture.md
- docs/environment-baseline.md
- docs/functional-requirements.md
- docs/non-functional-requirements.md
- docs/application-architecture.md
- docs/api-contracts.md
- docs/data-models.md
- docs/reliability-conventions.md

Treat documented requirements as implementation contracts.

Report conflicting or ambiguous requirements.

Do not silently change API contracts or architecture.

## 7. Security Requirements

Never hardcode credentials.

Never commit secrets, tokens or private keys.

Use environment-based configuration.

Apply least privilege.

Validate untrusted inputs.

Prevent sensitive information disclosure in logs and errors.

Use authenticated and authorized access where required.

Maintain secure container and Kubernetes configurations.

Run dependency and container vulnerability scans.

Do not suppress security findings without justification.

## 8. Reliability Requirements

Implement structured JSON logging.

Use UTC timestamps.

Implement correlation identifier propagation.

Use standardized RFC 9457 API error responses.

Implement explicit dependency timeouts.

Use bounded retries with backoff.

Prevent duplicate business effects.

Implement transactional outbox processing.

Implement durable messaging and consumer deduplication.

Implement dead-letter queues and authorized replay.

Maintain appropriate liveness and readiness checks.

Do not claim exactly-once delivery or distributed atomicity.

Verify failure recovery through controlled tests.

## 9. Testing Requirements

Use Java 21 for all Maven operations.

Set JAVA_HOME locally for project commands when required.

Run tests without skipping failures.

Maintain unit, integration, security and reliability tests.

Validate actual HTTP responses.

Validate database persistence using PostgreSQL.

Verify asynchronous message processing.

Verify duplicate message handling.

Verify authorization and access control.

Validate deployment manifests.

Test recovery from controlled dependency failures.

Record expected and actual test results.

Never weaken assertions merely to make tests pass.

## 10. Resource Management

The development workstation has approximately 16 GB RAM.

Avoid unnecessary parallel builds.

Use bounded JVM memory settings where appropriate.

Start resource-intensive services incrementally.

Use dedicated ConnectBridge resources.

Clean up only temporary resources created by the current task.

Do not prune unrelated Docker resources.

## 11. Git and Change Management

Inspect Git status before starting work.

Preserve existing uncommitted work.

Do not reset or discard user changes.

Do not force push.

Do not commit or push without explicit approval.

Keep generated artifacts and runtime secrets out of Git.

Review changed files before milestone completion.

## 12. Development Roadmap

Phase 0: Environment cleanup - completed
Phase 1: Development tools - completed
Phase 2: Repository and documentation - completed
Phase 3: Terraform infrastructure - completed
Phase 4: Ansible automation - completed
Phase 5: Local Kubernetes infrastructure - completed
Phase 6: Spring Boot application development - active
Phase 7: Apache Camel middleware
Phase 8: RabbitMQ messaging
Phase 9: Keycloak authentication and authorization
Phase 10: Kong API Gateway
Phase 11: Helm application deployment
Phase 12: Trivy security scanning
Phase 13: Grafana, Alloy and Loki observability
Phase 14: GitHub Actions CI
Phase 15: Integration, security and reliability testing
Phase 16: User acceptance testing
Phase 17: Final documentation and release

Do not restart completed phases.

Run relevant regression checks when changes affect them.

## 13. Milestone Completion Reports

At the end of each assigned milestone, report:

- Implementation summary
- Files created or modified
- Important commands executed
- Engineering decisions and reasons
- Automated tests executed
- Actual test results
- Security findings
- Known limitations
- Remaining work
- Recommended next milestone
- Git status

Distinguish verified facts from assumptions.

Do not mark a milestone complete when acceptance criteria fail.

## 14. Learning Requirements

Explain important technologies and architectural patterns.

Explain how components interact.

Explain meaningful troubleshooting and recovery procedures.

Prioritize practical operational understanding.

Avoid excessive repetitive explanations of basic commands.

## 15. Execution Strategy

Work autonomously within the assigned milestone.

Inspect, implement, test, troubleshoot and retest.

Group related implementation tasks.

Avoid unnecessary pauses for routine file creation.

Request approval for destructive operations, architecture
changes, elevated privileges and Git commits or pushes.

Stop at the assigned milestone boundary.

Maintain quality while accelerating development.
