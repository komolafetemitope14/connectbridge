# ConnectBridge

A cloud-native microservices project exploring how modern applications are built, deployed, secured and monitored.

![Java](https://img.shields.io/badge/Java-21-orange)
![Docker](https://img.shields.io/badge/Docker-2496ED)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5)
![GitHub Actions](https://img.shields.io/badge/GitHub-Actions-2088FF)

## Overview

ConnectBridge is an end-to-end DevOps and DevSecOps project that brings application development, infrastructure automation, security and observability into a single environment.

The idea behind the project was to understand how the different parts of a modern application work together, from receiving a user request to processing information, communicating with other services and monitoring the system.

The project was developed progressively, starting with Java microservices before introducing containers, Kubernetes, automated testing, infrastructure management and security controls.

## System Architecture

![ConnectBridge system architecture](docs/images/architecture.png)

ConnectBridge separates application responsibilities into different components.

Kong acts as the entry point for API requests, Keycloak manages authentication, Java microservices handle business operations, PostgreSQL stores information and RabbitMQ enables communication between services.

Kubernetes manages the application containers, while monitoring and logging tools provide visibility into the environment.

### Practical Use Cases

The architecture can be adapted to several real-world scenarios.

| Industry | Potential use case |
|---|---|
| E-commerce | Order processing and inventory management |
| Financial services | Account management and transaction workflows |
| Logistics | Shipment tracking and event processing |
| SaaS | Customer applications and background tasks |
| Enterprise IT | Internal services and centralized authentication |

These examples represent potential applications of the architecture.

## Technology Stack

| Component | Technology |
|---|---|
| Application | Java 21, Maven |
| Database | PostgreSQL |
| Messaging | RabbitMQ |
| Authentication | Keycloak |
| API gateway | Kong |
| Containers | Docker, Docker Compose |
| Orchestration | Kubernetes, kind, Helm |
| Infrastructure automation | Terraform, Ansible |
| Continuous integration | GitHub Actions |
| Security | Trivy, RBAC, NetworkPolicies |
| Monitoring | Prometheus |
| Centralized logging | Grafana, Loki, Alloy |
| Scripting | Bash, Python |

## Deployment and Automation

![ConnectBridge CI/CD pipeline](docs/images/ci-pipeline.png)

The project uses automated workflows to reduce manual deployment and verification tasks.

Docker packages application components into containers, Helm manages Kubernetes deployment configurations, and Terraform and Ansible support infrastructure automation.

GitHub Actions runs verification workflows covering application tests, infrastructure configuration and security assessment.

Trivy assesses vulnerabilities, secrets and misconfigurations. Security policies are designed to prevent unacceptable findings or incomplete evidence from being treated as successful release verification.

## Platform Overview

The following generated previews illustrate how the platform's tools can be used during everyday operations. They contain example data and are not screenshots captured from the running deployment.

### Keycloak — Authentication

![Keycloak interface illustration](docs/images/screenshots/keycloak.png)

Keycloak provides centralized identity and access management, allowing application services to use a shared authentication platform.

### RabbitMQ — Messaging

![RabbitMQ interface illustration](docs/images/screenshots/rabbitmq.png)

RabbitMQ allows services to exchange messages and process tasks independently. This is useful for background operations and communication between distributed application components.

### Prometheus — Monitoring

![Prometheus interface illustration](docs/images/screenshots/prometheus.png)

Prometheus collects metrics from configured targets, helping engineers monitor application availability, performance and infrastructure health.

### Grafana — Observability

![Grafana interface illustration](docs/images/screenshots/grafana.png)

Grafana provides an interface for exploring operational data. ConnectBridge uses Grafana with Loki and Alloy for centralized logging.

The illustration shows an example metrics dashboard rather than a verified dashboard from the deployed environment.

## Testing and Verification

The project includes automated application testing, infrastructure validation, configuration assessment and security policy enforcement.

The following results were recorded during local development.

| Verification | Recorded result |
|---|---|
| Java regression tests | 94 passed |
| Python verification tests | 129 passed |
| Helm deployment profiles | 7 validated |
| Kubernetes resources | 104 validated |
| Terraform and Ansible | Validation passed |
| Prometheus scrape jobs | 10 validated |
| Prometheus rules | 9 validated |
| Source and Java security assessment | Previously passed |

These are historical verification results, not fresh acceptance results for the latest revision.

### Engineering Challenges

Some of the challenges encountered during development included:

- Managing communication between application services.
- Resolving Kubernetes configuration and ownership conflicts.
- Investigating dependency compatibility issues.
- Identifying and addressing security vulnerabilities.
- Making automated verification reproducible.
- Working around hardware limitations during large source builds.

These challenges shaped the project's approach to automation, troubleshooting and security.

### Project Status

The application, infrastructure and CI implementation have undergone local verification.

Final Grafana and Alloy security remediation, candidate image acceptance and complete release verification remain outstanding.

The remediation source files and continuation procedures are preserved in the repository so the remaining work can be resumed on a more capable computer.

This repository represents a source-code handover, not a fully security-approved production release.

## Getting Started

Clone the repository:

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git
cd connectbridge
```

The development environment requires Linux, Java 21, Maven, Docker, Python and the relevant infrastructure tools.

Run the portable application verification workflow:

```bash
bash scripts/ci/run-portable-ci.sh
```

After provisioning the required tools, run infrastructure and security verification:

```bash
bash scripts/ci/run-infrastructure-ci.sh
bash scripts/ci/run-security-ci.sh
```

For the remaining resource-intensive builds, a computer with 32 GB RAM, eight CPU cores and at least 100 GB of available SSD storage is recommended.

## Documentation

Detailed verification procedures and continuation instructions are available separately.

- [Phase 14 Verification](docs/phase-14-verification.md)
- [Deferred Verification and Continuation Guide](docs/deferred-verification.md)
- [Alloy Remediation Source](security/trivy/remediation/alloy/)
- [GitHub Actions Workflow](.github/workflows/ci.yml)

## Author

Temitope Komolafe
