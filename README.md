# ConnectBridge

**Cloud-Native Microservices | DevOps | DevSecOps | Platform Engineering**

ConnectBridge is a hands-on engineering project focused on building, deploying, securing and operating a distributed application using modern cloud-native technologies.

![Java](https://img.shields.io/badge/Java-21-orange)
![Docker](https://img.shields.io/badge/Docker-2496ED)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5)
![Terraform](https://img.shields.io/badge/Terraform-844FBA)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF)
![Linux](https://img.shields.io/badge/Linux-FCC624)

## Overview

Building an application is only one part of delivering a reliable software system. The application also needs to be deployed, secured, monitored, tested and maintained as its infrastructure and dependencies evolve.

ConnectBridge was developed to explore these responsibilities through a practical microservices environment.

The project started with Java application services and gradually expanded to include asynchronous messaging, centralized authentication, API management, container orchestration, infrastructure automation, continuous integration, security assessment and observability.

Rather than treating these technologies as separate exercises, ConnectBridge brings them together within a single engineering project.

## Project Objectives

The main objectives were to:

- Build independent application services with clearly defined responsibilities.
- Enable communication between distributed services.
- Implement centralized authentication and API management.
- Package and deploy applications using containers and Kubernetes.
- Automate infrastructure configuration and verification.
- Integrate security assessment into the development workflow.
- Monitor application behaviour and investigate operational issues.
- Establish a repeatable approach to testing and troubleshooting.

## System Architecture

![ConnectBridge left-to-right system architecture](docs/images/architecture.png)

The architecture separates application processing, authentication, data storage, messaging and operational visibility into distinct components.

The architecture follows a left-to-right flow, beginning with client requests and API management, followed by authentication, application services, persistent storage, asynchronous messaging and operational monitoring.

The diagram is an illustrative representation of the logical system architecture, rather than an exact Kubernetes network topology. Prometheus handles metrics collection, while Alloy, Loki and Grafana support centralized logging.

### Application Services

| Service | Responsibility |
|---|---|
| CRM | Customer information and management |
| Inventory | Product and inventory operations |
| Billing | Billing-related business operations |
| Middleware | Integration and coordination between services |

The services are developed using Java 21 and managed as independent application components.

### How ConnectBridge Works

1. A client sends an API request through Kong.
2. Keycloak provides centralized identity and authentication capabilities.
3. Application services process the relevant business operations.
4. PostgreSQL provides persistent data storage.
5. RabbitMQ supports asynchronous communication between services.
6. Kubernetes manages application workloads and supporting infrastructure.
7. Prometheus collects configured metrics, while Alloy, Loki and Grafana support centralized logging and operational visibility.

This separation makes it easier to maintain individual components, investigate failures and introduce infrastructure changes without redesigning the entire application.

## Practical Use Cases

Although ConnectBridge was developed as an engineering project, its architectural approach can be adapted to several business environments.

| Industry | Potential application |
|---|---|
| E-commerce | Customer management, inventory updates and billing workflows |
| Financial services | Distributed transaction processing and service integration |
| Logistics | Event-driven shipment and inventory management |
| SaaS platforms | Independent application services and centralized authentication |
| Enterprise IT | Integration between internal business systems |
| Platform engineering | Standardized deployment, monitoring and security workflows |

These are potential applications of the architecture rather than claims of existing commercial deployments.

## Technology Stack

| Category | Technologies |
|---|---|
| Application development | Java 21, Maven |
| Database | PostgreSQL |
| Message broker | RabbitMQ |
| Identity management | Keycloak |
| API management | Kong |
| Containerization | Docker, Docker Compose |
| Container orchestration | Kubernetes, kind |
| Kubernetes packaging | Helm |
| Infrastructure as Code | Terraform |
| Configuration management | Ansible |
| Continuous integration | GitHub Actions |
| Security assessment | Trivy |
| Metrics and monitoring | Prometheus |
| Log collection | Grafana Alloy |
| Log aggregation | Grafana Loki |
| Operational visualization | Grafana |
| Automation and scripting | Python, Bash |
| Operating environment | Linux |

## Infrastructure and Deployment

The infrastructure was developed progressively, beginning with local application execution before moving to Docker Compose and Kubernetes.

Docker provides a consistent environment for packaging application services and their dependencies. Kubernetes introduces workload management, service discovery, persistent storage and deployment configuration.

Helm organizes Kubernetes resources into reusable deployment profiles, while Terraform and Ansible support infrastructure and configuration automation.

The deployment configuration also incorporates:

- Kubernetes namespaces and workload separation.
- Persistent storage for stateful components.
- Resource requests and limits.
- Application health checks.
- Role-based access control.
- Network policies.
- Image version and digest management.

The local Kubernetes environment uses kind, allowing infrastructure behaviour to be explored without requiring a paid cloud environment.

## Continuous Integration and Security

![ConnectBridge CI Verification Workflow](docs/images/ci-pipeline.png)

ConnectBridge includes a GitHub Actions workflow supported by Bash and Python verification scripts.

The workflow is organized around three main verification areas.

| Verification area | Responsibilities |
|---|---|
| CI tooling | Shell syntax, Python validation and automated tooling tests |
| Java regression | Maven builds, application tests and source security assessment |
| Infrastructure | Terraform, Ansible, Helm, Prometheus and configuration security validation |

The configuration security gate, originally planned in the workflow design, has since been implemented.

### DevSecOps Approach

Security assessment is incorporated into the engineering workflow rather than being treated as a separate activity after deployment.

The project includes controls for:

- Container image vulnerability assessment.
- Java dependency vulnerability assessment.
- Source-code secret detection.
- Infrastructure and Kubernetes configuration scanning.
- Image integrity and provenance verification.
- Security exception management.
- Evidence-based policy enforcement.

Trivy provides scanning capabilities, while Python-based policy gates evaluate findings and verification evidence.

The security workflow distinguishes between acceptable findings, findings requiring remediation and incomplete verification evidence.

Final release acceptance requires additional verification beyond successful source publication.

## Monitoring and Observability

Monitoring and logging provide visibility into the behaviour of distributed applications and their supporting infrastructure.

The following interface illustrations use example data to demonstrate the roles of the platform tools. They are generated previews, not screenshots captured from the running deployment.

### Prometheus

![Prometheus monitoring interface illustration](docs/images/screenshots/prometheus.png)

Prometheus collects metrics from configured application and infrastructure targets.

It provides a foundation for investigating service availability, resource consumption and application performance through metric queries and monitoring rules.

### Grafana

![Grafana dashboard illustration](docs/images/screenshots/grafana.png)

Grafana provides an interface for exploring operational information.

ConnectBridge incorporates Grafana, Loki and Alloy for centralized logging, helping engineers investigate application behaviour and operational problems.

The dashboard above illustrates a possible metrics visualization rather than a verified dashboard from the deployed environment.

### Keycloak

![Keycloak administration interface illustration](docs/images/screenshots/keycloak.png)

Keycloak provides centralized identity and access management.

It introduces a dedicated authentication component instead of requiring every application service to manage identity independently.

### RabbitMQ

![RabbitMQ management interface illustration](docs/images/screenshots/rabbitmq.png)

RabbitMQ supports asynchronous communication between application services.

Its management interface provides visibility into queues, exchanges, connections and message processing, which is useful when troubleshooting distributed workflows.

## Engineering Challenges and Solutions

Several practical engineering challenges emerged during the development of ConnectBridge.

| Challenge | Engineering approach |
|---|---|
| Service communication | Introduced asynchronous messaging and separated service responsibilities |
| Environment consistency | Containerized application components and dependencies |
| Deployment complexity | Organized Kubernetes resources into Helm deployment profiles |
| Kubernetes ownership conflicts | Implemented strict server-side dry-run validation and conflict diagnostics |
| Dependency vulnerabilities | Introduced vulnerability assessment and targeted remediation procedures |
| Incomplete security evidence | Implemented evidence integrity and coverage checks |
| Binary documentation assets | Added checksum-bound validation and controlled source assessment |
| Dependency compatibility | Developed targeted source corrections and regression tests |
| Hardware limitations | Preserved remediation patches and documented continuation procedures |

These challenges provided practical experience in troubleshooting, infrastructure reliability, automation and security engineering.

## Testing and Verification

ConnectBridge underwent several stages of local application, infrastructure and security verification.

| Verification | Previously recorded result |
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

These results represent recorded development milestones. They do not constitute a fresh release acceptance assessment of the latest repository revision.

## Repository Organization

The repository separates application development, deployment, infrastructure, security and documentation.

| Directory | Purpose |
|---|---|
| `services/` | Java application services |
| `database/` | Database configuration |
| `messaging/` | RabbitMQ configuration |
| `identity/` | Identity management configuration |
| `gateway/` | API gateway configuration |
| `deployment/` | Kubernetes and Helm deployment resources |
| `infrastructure/` | Infrastructure automation |
| `observability/` | Monitoring and logging configuration |
| `security/` | Security assessment, policies and remediation |
| `scripts/` | Automation and verification scripts |
| `tests/` | Supporting test resources |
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

Review the relevant documentation before running these workflows.

For resource-intensive dependency compilation and container image builds, a Linux computer with 32 GB RAM, eight CPU cores and at least 100 GB of available SSD storage is recommended.

## Project Status

The application, infrastructure configuration, automation scripts, security tooling and documentation are preserved in this repository.

The project has reached its source-code handover milestone, with previous local verification results and continuation procedures documented.

Remaining work includes:

- Completing the Alloy dependency remediation build.
- Addressing outstanding Grafana security findings.
- Reviewing outstanding security exceptions.
- Verifying remediated container images and their provenance.
- Completing hosted CI and final release acceptance.

These activities were deferred because of the resource limitations of the original development environment.

The repository is not presented as a fully security-approved production release.

## Documentation

Additional technical details and continuation procedures are available in the following resources:

- [Phase 14 Verification](docs/phase-14-verification.md)
- [Deferred Verification and Continuation Guide](docs/deferred-verification.md)
- [Alloy Remediation Source](security/trivy/remediation/alloy/)
- [GitHub Actions Workflow](.github/workflows/ci.yml)

## Author

Temitope Komolafe
