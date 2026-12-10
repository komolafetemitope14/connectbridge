# ConnectBridge

**Cloud-Native Microservices | DevOps | DevSecOps | Platform Engineering**

ConnectBridge is a hands-on engineering project that demonstrates how distributed applications can be developed, deployed, secured, monitored and maintained using modern infrastructure and automation tools.

![Java](https://img.shields.io/badge/Java-21-orange)
![Docker](https://img.shields.io/badge/Docker-2496ED)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5)
![Terraform](https://img.shields.io/badge/Terraform-844FBA)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF)
![Linux](https://img.shields.io/badge/Linux-FCC624)

## Overview

Building an application is one part of delivering a reliable software system. The application also needs to communicate with other services, handle authentication, store information securely and remain manageable as its infrastructure grows.

ConnectBridge was developed to explore these responsibilities within a practical microservices environment.

The project started with Java application services and gradually expanded to include asynchronous messaging, centralized authentication, API management, container orchestration, infrastructure automation, continuous integration, security assessment and observability.

The focus was not simply on installing different technologies, but on understanding how they work together throughout the software development and deployment lifecycle.

## Project Objectives

- Develop independent application services with clearly defined responsibilities.
- Establish communication between distributed services.
- Implement centralized authentication and API management.
- Deploy containerized applications using Kubernetes.
- Automate infrastructure configuration and verification.
- Integrate security assessment into the development workflow.
- Monitor application behaviour and investigate operational issues.
- Establish repeatable testing and troubleshooting procedures.

## System Architecture

![ConnectBridge System Architecture](docs/images/architecture.png)

The ConnectBridge architecture brings together application services, identity management, messaging, persistent storage, monitoring and infrastructure automation.

Each component has a specific responsibility, making the environment easier to maintain, troubleshoot and extend.

The diagram represents the logical system architecture rather than an exact Kubernetes network topology.

### Application Services

| Service | Responsibility |
|---|---|
| CRM | Customer information and management |
| Inventory | Product and inventory operations |
| Billing | Billing-related business operations |
| Middleware | Integration and coordination between services |

The application services are developed using Java 21 and managed as independent components.

### How ConnectBridge Works

1. Clients interact with application APIs through Kong.
2. Keycloak provides centralized identity and authentication capabilities.
3. Java microservices handle their respective business operations.
4. PostgreSQL provides persistent data storage.
5. RabbitMQ enables asynchronous communication between services.
6. Kubernetes manages application workloads and supporting infrastructure.
7. Prometheus collects configured metrics, while Alloy, Loki and Grafana support centralized logging and operational visibility.

Separating these responsibilities allows individual components to be maintained and investigated without redesigning the entire application.

## Practical Use Cases

The architectural approach used in ConnectBridge can be adapted to different business environments.

| Industry | Potential application |
|---|---|
| E-commerce | Customer management, inventory updates and billing workflows |
| Financial services | Distributed transaction processing and service integration |
| Logistics | Event-driven inventory and shipment management |
| SaaS platforms | Independent application services and centralized authentication |
| Enterprise IT | Communication between internal business systems |
| Platform engineering | Standardized deployment, monitoring and security workflows |

These examples illustrate potential applications of the architecture rather than existing commercial deployments.

## Technology Stack

| Category | Technology |
|---|---|
| Application development | Java 21, Maven |
| Database | PostgreSQL |
| Message broker | RabbitMQ |
| Identity management | Keycloak |
| API gateway | Kong |
| Containerization | Docker, Docker Compose |
| Container orchestration | Kubernetes, kind |
| Kubernetes packaging | Helm |
| Infrastructure as Code | Terraform |
| Configuration management | Ansible |
| Continuous integration | GitHub Actions |
| Security assessment | Trivy |
| Metrics collection | Prometheus |
| Log collection | Grafana Alloy |
| Log aggregation | Grafana Loki |
| Operational visualization | Grafana |
| Automation and scripting | Python, Bash |
| Operating environment | Linux |

## Infrastructure and Deployment

ConnectBridge was developed progressively, moving from local application execution to containerized environments and Kubernetes orchestration.

Docker packages application services and their dependencies into consistent environments. Kubernetes provides workload management, service discovery, persistent storage and deployment configuration.

Helm organizes Kubernetes resources into reusable deployment profiles, while Terraform and Ansible support infrastructure and configuration automation.

The infrastructure configuration incorporates:

- Kubernetes namespaces and workload separation.
- Persistent storage for stateful components.
- Resource requests and limits.
- Application health checks.
- Role-based access control.
- Network policies.
- Container image version and digest management.

The local Kubernetes environment uses kind, allowing deployment behaviour and infrastructure reliability to be explored without requiring a paid cloud environment.

## Continuous Integration and Security

![ConnectBridge CI Verification Workflow](docs/images/ci-pipeline.png)

ConnectBridge uses GitHub Actions alongside Bash and Python automation scripts to support repeatable application, infrastructure and security verification.

The workflow is organized into three main verification areas.

| Verification area | Responsibilities |
|---|---|
| CI tooling | Shell syntax checks, Python validation and automated tooling tests |
| Java regression | Maven builds, application tests and source security assessment |
| Infrastructure validation | Terraform, Ansible, Helm, Prometheus and configuration security assessment |

The configuration security gate shown as planned in the original workflow diagram has since been implemented.

### DevSecOps Approach

Security assessment is integrated into the development workflow rather than being treated as a separate activity after deployment.

The project includes tooling and controls for:

- Container image vulnerability assessment.
- Java dependency vulnerability assessment.
- Source-code secret detection.
- Infrastructure configuration scanning.
- Kubernetes security configuration assessment.
- Container image integrity and provenance verification.
- Security exception management.
- Evidence-based policy enforcement.

Trivy provides scanning capabilities, while Python-based policy gates evaluate security findings and supporting verification evidence.

The security workflow distinguishes between acceptable findings, findings requiring remediation and incomplete verification evidence.

Successful source publication does not replace final security and release acceptance.

## Monitoring and Observability

Monitoring and logging are important when operating distributed applications. They help engineers understand application behaviour, investigate failures and identify infrastructure problems.

ConnectBridge incorporates Prometheus, Grafana, Loki and Alloy to support operational visibility.

The following interface illustrations contain example data. They are generated previews intended to explain the platform tools, not screenshots captured from the running deployment.

### Prometheus — Metrics and Monitoring

![Prometheus monitoring interface](docs/images/screenshots/prometheus.png)

Prometheus collects metrics from configured application and infrastructure targets.

Metric queries and monitoring rules provide a foundation for investigating service availability, resource consumption and application performance.

### Grafana — Operational Visibility

![Grafana dashboard illustration](docs/images/screenshots/grafana.png)

Grafana provides an interface for exploring operational information.

ConnectBridge incorporates Grafana, Loki and Alloy for centralized logging, helping engineers investigate application behaviour and operational problems.

The illustration demonstrates a possible metrics dashboard rather than a verified dashboard from the deployed environment.

### Keycloak — Identity and Access Management

![Keycloak administration interface](docs/images/screenshots/keycloak.png)

Keycloak provides centralized identity and access management.

Using a dedicated authentication component separates identity management from application business logic and supports consistent access controls across services.

### RabbitMQ — Asynchronous Messaging

![RabbitMQ management interface](docs/images/screenshots/rabbitmq.png)

RabbitMQ allows application services to communicate asynchronously and process tasks independently.

Its management interface provides visibility into queues, exchanges, connections and message processing, which is useful when investigating distributed application workflows.

## Engineering Challenges and Solutions

Several practical engineering challenges were encountered during the development of ConnectBridge.

| Challenge | Engineering approach |
|---|---|
| Distributed service communication | Introduced asynchronous messaging and separated application responsibilities |
| Environment consistency | Containerized application components and their dependencies |
| Deployment complexity | Organized Kubernetes resources into reusable Helm deployment profiles |
| Kubernetes ownership conflicts | Implemented strict server-side dry-run validation and conflict diagnostics |
| Dependency vulnerabilities | Introduced security assessment and targeted remediation procedures |
| Incomplete security evidence | Implemented evidence integrity and coverage checks |
| Binary documentation assets | Added checksum-bound validation and controlled source assessment |
| Dependency compatibility | Developed targeted source corrections and regression tests |
| Hardware limitations | Preserved remediation patches and documented continuation procedures |

Working through these challenges provided practical experience in infrastructure troubleshooting, dependency management, automation, application reliability and security engineering.

## Testing and Verification

ConnectBridge underwent several stages of local application, infrastructure and security verification.

The following results were recorded during development.

| Verification area | Recorded result |
|---|---|
| Java regression tests | 94 passed |
| Python verification tests | 129 passed |
| Helm deployment profiles | 7 validated |
| Kubernetes resources | 104 validated |
| Kubernetes API validation | Passed |
| Terraform validation | Passed |
| Ansible validation | Passed |
| Prometheus scrape jobs | 10 validated |
| Prometheus rules | 9 validated |
| Source and Java security assessment | Previously passed |
| Documentation image regression tests | 7 passed |

These results represent previously recorded development milestones rather than fresh acceptance results for the latest repository revision.

## Repository Organization

The repository separates application development, infrastructure, deployment, security and operational configuration.

| Directory | Purpose |
|---|---|
| `database/` | Database configuration |
| `messaging/` | RabbitMQ configuration |
| `identity/` | Identity management configuration |
| `gateway/` | API gateway configuration |
| `deployment/` | Kubernetes and Helm deployment resources |
| `infrastructure/` | Infrastructure automation |
| `observability/` | Monitoring and logging configuration |
| `security/` | Security assessment, policies and remediation |
| `scripts/` | Automation and verification scripts |
| `.github/workflows/` | Continuous integration workflows |
| `docs/` | Architecture, verification and continuation documentation |

## Getting Started

### Prerequisites

The development environment uses Linux and the following tools:

- Java 21 and Maven
- Docker and Docker Compose
- Kubernetes, kubectl and kind
- Helm
- Terraform and Ansible
- Python and Bash
- Trivy
- Git

### Clone the Repository

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git

cd connectbridge
```

### Application Verification

Run the portable application verification workflow:

```bash
bash scripts/ci/run-portable-ci.sh
```

### Infrastructure Verification

After provisioning the required infrastructure tools:

```bash
bash scripts/ci/run-infrastructure-ci.sh
```

### Security Verification

After provisioning the required security tools:

```bash
bash scripts/ci/run-security-ci.sh
```

Review the verification and continuation documentation before executing these workflows.

For resource-intensive dependency compilation and container image builds, a Linux computer with 32 GB RAM, eight CPU cores and at least 100 GB of available SSD storage is recommended.

## Project Status

ConnectBridge has reached its source-code handover milestone. The application source, infrastructure configuration, automation scripts, security tooling, remediation patches and technical documentation are preserved in this repository.

The remaining activities include:

- Completing the Alloy dependency remediation build.
- Addressing outstanding Grafana security findings.
- Reviewing overdue security exceptions.
- Verifying remediated container images and their provenance.
- Completing hosted CI and final release acceptance.

Resource-intensive verification activities were deferred because of the hardware limitations of the original development environment.

The continuation procedures are documented to support further development on a more capable computer.

This repository is not presented as a fully security-approved production release.

## Documentation

Additional technical details, verification procedures and continuation instructions are available below.

- [Phase 14 Verification](docs/phase-14-verification.md)
- [Deferred Verification and Continuation Guide](docs/deferred-verification.md)
- [Alloy Remediation Source](security/trivy/remediation/alloy/)
- [GitHub Actions Workflow](.github/workflows/ci.yml)

## Author

Temitope Komolafe
