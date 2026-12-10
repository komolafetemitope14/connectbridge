# ConnectBridge

### A practical journey into DevOps, DevSecOps and Cloud-Native Engineering

![Java](https://img.shields.io/badge/Java-21-orange)
![Docker](https://img.shields.io/badge/Docker-2496ED)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5)
![Terraform](https://img.shields.io/badge/Terraform-844FBA)
![Ansible](https://img.shields.io/badge/Ansible-EE0000)
![GitHub Actions](https://img.shields.io/badge/GitHub-Actions-2088FF)
![Grafana](https://img.shields.io/badge/Grafana-F46800)
![Trivy](https://img.shields.io/badge/Security-Trivy-blue)

## About the Project

ConnectBridge started with a simple question:

**What does it actually take to build an application, deploy it, secure it and keep it running?**

I wanted to move beyond learning individual DevOps tools in isolation and understand how they work together in a real engineering environment.

I built ConnectBridge as a Java-based microservices platform, gradually introducing containerization, infrastructure automation, authentication, messaging, Kubernetes, continuous integration, security scanning and monitoring.

The project brings software development and infrastructure operations together, demonstrating the journey from application source code to a deployed and observable system.

## Why This Project Matters

Think about what happens when you place an order on an online shopping platform.

Behind that single action, several systems need to work together:

- Your identity must be verified.
- Your request must reach the right application.
- Your information must be stored.
- Other services may need to process your request.
- Engineers need to know when something goes wrong.
- Application updates must be tested before release.

ConnectBridge demonstrates the engineering foundations that make this possible.

The same architectural approach can be adapted to:

| Industry | Potential application |
|---|---|
| E-commerce | Order processing and inventory management |
| FinTech | Account management and transaction workflows |
| Logistics | Shipment tracking and event processing |
| SaaS | Customer-facing applications and background processing |
| Enterprise IT | Shared authentication and internal business services |

These are potential applications of the architecture, rather than fully implemented industry-specific products.

## How ConnectBridge Works

![ConnectBridge Architecture](docs/images/architecture.png)

*ConnectBridge system architecture.*

Each component has a specific responsibility:

1. **Keycloak** verifies the identity of users.
2. **Kong** provides a controlled entry point for application requests.
3. **Java microservices** process business operations.
4. **PostgreSQL** stores persistent information.
5. **RabbitMQ** allows services to exchange messages.
6. **Kubernetes** manages the running application containers.
7. **Monitoring and logging tools** help engineers understand system behaviour.

By separating these responsibilities, individual components can be maintained and developed without placing every operation inside one large application.

## A Look Inside the Platform

The following interface illustrations show how the technologies used in ConnectBridge support everyday engineering operations.

They contain example data and are generated previews, not screenshots captured from the running deployment.

### Identity and Access Management — Keycloak

![Keycloak illustrative preview](docs/images/screenshots/keycloak.png)

Keycloak provides centralized authentication and access management.

Instead of building a separate login system for every application service, identity management can be handled through a common platform.

### Service Communication — RabbitMQ

![RabbitMQ illustrative preview](docs/images/screenshots/rabbitmq.png)

RabbitMQ allows application services to communicate asynchronously.

For example, an order can be accepted while another service processes a related task in the background.

This helps reduce direct dependencies between application components.

### System Monitoring — Prometheus

![Prometheus illustrative preview](docs/images/screenshots/prometheus.png)

Prometheus collects metrics from configured application and infrastructure targets.

It helps engineers investigate questions such as whether services are available, whether resource consumption is increasing and whether monitoring targets are responding.

### Logging and Troubleshooting — Grafana

![Grafana illustrative preview](docs/images/screenshots/grafana.png)

Grafana, Loki and Grafana Alloy provide the foundation for centralized logging and operational visibility.

Instead of searching through individual containers for errors, engineers can investigate collected logs through a central interface.

This is particularly useful when troubleshooting distributed applications.

## Automation, Deployment and Security

![ConnectBridge CI/CD Pipeline](docs/images/ci-pipeline.png)

*ConnectBridge continuous integration and release verification architecture.*

One of my main goals was to reduce manual engineering work and make verification repeatable.

I used Docker to package application components, Kubernetes and Helm to manage workloads, and Terraform and Ansible to support infrastructure automation.

GitHub Actions provides automated verification workflows covering application tests, infrastructure configuration and security assessment.

Trivy is used to assess vulnerabilities, secrets and infrastructure misconfigurations.

The project also includes security policy enforcement, evidence integrity checks and time-limited vulnerability exceptions.

The objective is not simply to deploy software quickly, but to make informed decisions about whether software is ready for release.

## Technology Stack

| Area | Technologies |
|---|---|
| Application | Java 21, Maven |
| Database | PostgreSQL |
| Messaging | RabbitMQ |
| Identity and API management | Keycloak, Kong |
| Containerization | Docker, Docker Compose |
| Orchestration | Kubernetes, kind, Helm |
| Infrastructure automation | Terraform, Ansible |
| Continuous integration | GitHub Actions |
| Security | Trivy, NetworkPolicies, RBAC |
| Monitoring | Prometheus |
| Logging and observability | Grafana, Loki, Alloy |
| Automation and scripting | Bash, Python |
| Version control | Git, GitHub |

## Testing, Challenges and Lessons Learned

Building ConnectBridge involved more than installing tools and writing configuration files.

I encountered dependency compatibility problems, Kubernetes ownership conflicts, security vulnerabilities, incomplete assessment evidence and hardware limitations during large source builds.

Solving these problems helped me understand the importance of reproducible environments, troubleshooting, security governance and reliable engineering documentation.

### Previously Completed Verification

| Verification | Recorded result |
|---|---|
| Java application regression tests | 94 passed |
| Python verification tests | 129 passed |
| Helm deployment profiles | 7 validated |
| Kubernetes resources | 104 validated |
| Terraform and Ansible | Validation passed |
| Prometheus scrape jobs | 10 validated |
| Prometheus rules | 9 validated |
| Source and Java security assessment | Previously passed |

These results were recorded during earlier local verification stages. They are not a fresh acceptance result for the latest repository revision.

### Current Status

The core application, infrastructure and CI implementation have undergone local verification.

Final Grafana and Alloy vulnerability remediation, candidate image acceptance and complete release verification remain outstanding.

I preserved the Alloy remediation source, dependency versions and continuation procedures so that the remaining work can be resumed on a more capable computer.

The repository is a source-code handover and engineering portfolio project, not a fully security-approved production release.

## Getting Started

Clone the repository:

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git

cd connectbridge
```

The main development environment requires Linux, Java 21, Maven, Docker, Python and the relevant infrastructure tools.

Run the portable application verification workflow:

```bash
bash scripts/ci/run-portable-ci.sh
```

After provisioning the required infrastructure and security tools, the following workflows can be executed:

```bash
bash scripts/ci/run-infrastructure-ci.sh

bash scripts/ci/run-security-ci.sh
```

For the remaining resource-intensive builds and release verification, a Linux computer with 32 GB RAM, eight CPU cores and at least 100 GB of available SSD storage is recommended.

### Documentation and Continuation Guide

- [Phase 14 Verification](docs/phase-14-verification.md)
- [Deferred Verification and Continuation Guide](docs/deferred-verification.md)
- [Preserved Alloy Remediation](security/trivy/remediation/alloy/)
- [GitHub Actions Workflow](.github/workflows/ci.yml)

## About Me

**Temitope Komolafe**

I built ConnectBridge to develop practical experience in DevOps, DevSecOps, cloud infrastructure, platform engineering and Site Reliability Engineering.

This project reflects my interest in understanding the entire application lifecycle, from development and deployment to security, monitoring and ongoing maintenance.

My biggest takeaway is that building an application is only one part of the job. Making it reliable, secure, observable and maintainable is equally important.

[Visit my GitHub profile](https://github.com/komolafetemitope14)

---

**ConnectBridge — Build. Automate. Secure. Observe. Improve.**

If you find this project interesting or useful, feel free to give it a star.
