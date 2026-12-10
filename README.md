# ConnectBridge

### An End-to-End Cloud-Native Microservices, DevOps, DevSecOps and Platform Engineering Project

![Java](https://img.shields.io/badge/Java-21-orange)
![Docker](https://img.shields.io/badge/Docker-Containerization-2496ED)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Orchestration-326CE5)
![Helm](https://img.shields.io/badge/Helm-Package%20Management-0F1689)
![Terraform](https://img.shields.io/badge/Terraform-Infrastructure%20as%20Code-844FBA)
![Ansible](https://img.shields.io/badge/Ansible-Automation-EE0000)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI%2FCD-2088FF)
![Prometheus](https://img.shields.io/badge/Prometheus-Monitoring-E6522C)
![Grafana](https://img.shields.io/badge/Grafana-Observability-F46800)
![Trivy](https://img.shields.io/badge/Trivy-Security%20Scanning-1904DA)
![Status](https://img.shields.io/badge/Status-Source%20Handover-blue)
![Release Verification](https://img.shields.io/badge/Release%20Verification-Pending-yellow)

---

## 1. Project Overview

ConnectBridge is a cloud-native microservices platform designed to demonstrate how modern distributed applications can be developed, secured, containerized, deployed, monitored and maintained using industry-standard software engineering and infrastructure automation practices.

The project brings together application development, DevOps, DevSecOps, infrastructure engineering, platform engineering and Site Reliability Engineering (SRE) principles within a single integrated environment.

Rather than focusing exclusively on application functionality, ConnectBridge explores the complete software delivery lifecycle: from source code and application dependencies to infrastructure provisioning, identity management, container orchestration, security assessment, monitoring and release verification.

The platform uses Java-based microservices, PostgreSQL, RabbitMQ, Keycloak and Kong, supported by Docker, Kubernetes, Helm, Terraform, Ansible and GitHub Actions.

Its observability architecture incorporates Prometheus, Grafana, Loki and Grafana Alloy.

ConnectBridge serves as both a practical engineering project and a reference architecture for organizations seeking to build secure, maintainable and observable distributed systems.

> **Project status:** Core application, infrastructure and CI implementation have undergone local verification. Final observability vulnerability remediation and complete release acceptance remain deferred. This repository represents a source-code handover, not a fully security-approved production release.

---

## 2. Table of Contents

- [Project Overview](#1-project-overview)
- [The Problem ConnectBridge Addresses](#3-the-problem-connectbridge-addresses)
- [Project Objectives](#4-project-objectives)
- [Real-World Applications and Use Cases](#5-real-world-applications-and-use-cases)
- [System Architecture](#6-system-architecture)
- [How ConnectBridge Works](#7-how-connectbridge-works)
- [Technology Stack](#8-technology-stack)
- [Application and Infrastructure Components](#9-application-and-infrastructure-components)
- [Development and Implementation Journey](#10-development-and-implementation-journey)
- [Containerization and Deployment](#11-containerization-and-deployment)
- [Infrastructure as Code](#12-infrastructure-as-code)
- [CI/CD Pipeline](#13-cicd-pipeline)
- [DevSecOps and Security Architecture](#14-devsecops-and-security-architecture)
- [Observability and Monitoring](#15-observability-and-monitoring)
- [Reliability and Operational Engineering](#16-reliability-and-operational-engineering)
- [Repository Structure](#17-repository-structure)
- [Getting Started](#18-getting-started)
- [Testing and Verification](#19-testing-and-verification)
- [Engineering Challenges and Solutions](#20-engineering-challenges-and-solutions)
- [Security Remediation and Deferred Verification](#21-security-remediation-and-deferred-verification)
- [Resuming Development on Another Computer](#22-resuming-development-on-another-computer)
- [Engineering Principles](#23-engineering-principles)
- [Skills Demonstrated](#24-skills-demonstrated)
- [Future Improvements](#25-future-improvements)
- [Project Documentation](#26-project-documentation)
- [Contributing](#27-contributing)
- [Author](#28-author)
- [Conclusion](#29-conclusion)

---

## 3. The Problem ConnectBridge Addresses

Modern organizations increasingly depend on applications that must communicate across multiple services, process business transactions, manage user identities and remain operational as demand grows.

Traditional application architectures can become difficult to maintain when application functionality, infrastructure configuration, security controls and operational processes are tightly coupled.

Common challenges include:

- Difficulty scaling individual application components.
- Tight coupling between business services.
- Inconsistent development and deployment environments.
- Manual and error-prone infrastructure configuration.
- Weak authentication and authorization boundaries.
- Limited visibility into application failures.
- Uncontrolled communication between services.
- Inconsistent software release procedures.
- Vulnerabilities in application dependencies and container images.
- Difficulty reproducing deployments across environments.
- Insufficient evidence to support security and release decisions.

ConnectBridge addresses these challenges through a modular architecture in which application services, identity management, messaging, data persistence, infrastructure automation and operational visibility are treated as interconnected but independently manageable concerns.

The objective is not simply to make an application run.

The objective is to demonstrate how an application can be delivered through a repeatable, controlled and observable engineering process.

---

## 4. Project Objectives

ConnectBridge was developed around the following objectives:

1. Design and implement a distributed microservices architecture.
2. Establish controlled communication between application components.
3. Implement centralized authentication and authorization.
4. Provide a managed API entry point.
5. Support asynchronous communication through message queues.
6. Establish persistent data storage.
7. Package application components into containers.
8. Deploy and manage workloads using Kubernetes.
9. Automate infrastructure provisioning and configuration.
10. Implement repeatable CI/CD verification workflows.
11. Integrate security assessment into the software delivery lifecycle.
12. Establish centralized logging and application monitoring.
13. Validate infrastructure configuration before deployment.
14. Document engineering decisions and verification evidence.
15. Preserve reproducible remediation work for future development.

---

## 5. Real-World Applications and Use Cases

ConnectBridge demonstrates architectural patterns that can be adapted to several real-world business environments.

The following examples describe potential applications of the architecture rather than claims that every industry-specific feature has already been implemented.

### 5.1 E-Commerce and Order Management

An e-commerce organization may require independent services for customers, products, orders, inventory and transaction processing.

A ConnectBridge-style architecture can support:

- Centralized customer authentication.
- Controlled access to business APIs.
- Order creation and processing.
- Asynchronous communication between services.
- Independent deployment of business components.
- Monitoring of transaction failures.
- Centralized operational logging.

For example, an order can be accepted by an application service, persisted in a database and communicated to downstream components through RabbitMQ.

This reduces the need for every downstream operation to execute within the original client request.

### 5.2 Financial Technology Platforms

Financial technology organizations require strong identity controls, reliable transaction processing and visibility into application behavior.

The architectural patterns demonstrated by ConnectBridge can be adapted to:

- Customer account management.
- Transaction processing workflows.
- Payment-related event processing.
- Internal service communication.
- Operational monitoring.
- Security assessment and controlled releases.

Additional financial controls, regulatory compliance, transaction integrity mechanisms and independent security validation would be required for an actual financial production environment.

### 5.3 Logistics and Supply Chain Management

A logistics platform may need to coordinate orders, shipments, warehouse activities and delivery events.

Asynchronous messaging allows different components to process events independently while centralized monitoring provides visibility into operational failures.

Potential applications include:

- Shipment tracking.
- Inventory synchronization.
- Order fulfillment.
- Warehouse event processing.
- Delivery status updates.
- Operational dashboards.

### 5.4 Enterprise Internal Platforms

Organizations frequently operate multiple internal applications that require common authentication, infrastructure standards and deployment procedures.

ConnectBridge demonstrates patterns that can support:

- Shared identity management.
- Standardized application deployment.
- Centralized API access.
- Common security policies.
- Reusable infrastructure automation.
- Shared monitoring and logging services.

### 5.5 Software-as-a-Service Platforms

A SaaS organization can adapt the architecture to establish independently managed application components supported by centralized infrastructure and operational services.

Potential applications include:

- Customer-facing business APIs.
- Background processing.
- Account management.
- Service-level monitoring.
- Automated software verification.
- Controlled application releases.

Tenant isolation, billing and other SaaS-specific capabilities would require additional implementation.

### 5.6 DevOps and Platform Engineering Reference Environment

ConnectBridge can also serve as a practical environment for engineers learning or demonstrating:

- Microservices deployment.
- Kubernetes administration.
- Infrastructure as Code.
- Container security.
- CI/CD automation.
- Identity and access management.
- Observability.
- Incident investigation.
- Software supply chain security.
- Release governance.

---

## 6. System Architecture

ConnectBridge separates the application environment into several logical layers.

Each layer has a specific responsibility while contributing to the overall operation of the platform.

![ConnectBridge System Architecture](docs/images/architecture.png)

*Figure 1: ConnectBridge system architecture, illustrating the relationship between application services, identity management, API access, messaging, persistence, infrastructure and observability.*

### 6.1 Access Layer

The access layer provides a controlled entry point into the application environment.

Kong acts as the API gateway, supporting centralized routing and access management.

Instead of exposing every application service directly, the gateway provides a common interface through which application requests can be directed to the appropriate service.

### 6.2 Identity Layer

Keycloak provides centralized identity and access management.

Its responsibilities include:

- User authentication.
- Identity management.
- Token issuance.
- Role-based access control.
- Integration with protected application services.

Centralizing identity management reduces the need for individual services to implement separate authentication systems.

### 6.3 Application Layer

Java-based microservices implement application business logic.

The microservices architecture allows application responsibilities to be separated into smaller components that can be developed, tested and managed independently.

Application services interact with supporting infrastructure through defined interfaces.

### 6.4 Messaging Layer

RabbitMQ supports asynchronous communication between application components.

Message-based communication can reduce direct dependencies between services and allow background operations to be processed independently of client requests.

### 6.5 Data Layer

PostgreSQL provides relational data persistence.

Persistent storage separates durable application state from the lifecycle of individual application containers.

### 6.6 Infrastructure Layer

Docker, Kubernetes, Helm, Terraform and Ansible support the infrastructure and deployment lifecycle.

These technologies provide mechanisms for packaging, provisioning, configuring and operating the application environment.

### 6.7 Observability Layer

Prometheus, Grafana, Loki and Grafana Alloy support monitoring and operational visibility.

The observability layer provides mechanisms for collecting metrics and logs, investigating application behavior and identifying infrastructure or service failures.

---

## 7. How ConnectBridge Works

The following example illustrates a representative business request moving through the platform.

### Step 1 — Authentication

A client authenticates through the identity management system.

Keycloak issues an access token according to the configured identity and authorization policies.

### Step 2 — API Request

The client submits a request to the application through the API gateway.

The gateway provides a controlled entry point and routes the request according to the configured API rules.

### Step 3 — Application Processing

The appropriate microservice processes the request.

The service performs the required business operation and interacts with supporting infrastructure as necessary.

### Step 4 — Data Persistence

Where the operation requires persistent state, application data is stored in PostgreSQL.

This allows business information to survive application container restarts.

### Step 5 — Asynchronous Communication

Where an operation requires downstream processing, RabbitMQ provides a mechanism for publishing and consuming messages.

This allows components to communicate without requiring every operation to execute synchronously.

### Step 6 — Operational Visibility

Application and infrastructure metrics can be collected by Prometheus.

Application and infrastructure logs can be collected through Grafana Alloy and stored in Loki.

Grafana provides an interface for exploring configured observability data sources.

### Step 7 — Continuous Verification

Changes to the application and infrastructure can be evaluated through the CI workflow.

Application tests, configuration validation and security assessments provide evidence that supports engineering and release decisions.

---

## 8. Technology Stack

| Category | Technology | Responsibility |
|---|---|---|
| Application development | Java 21 | Microservices and business logic |
| Application build | Maven | Dependency and build management |
| Database | PostgreSQL | Relational data persistence |
| Messaging | RabbitMQ | Asynchronous communication |
| Identity management | Keycloak | Authentication and authorization |
| API management | Kong | API gateway and request routing |
| Containerization | Docker | Application packaging |
| Local integration | Docker Compose | Multi-container integration environments |
| Orchestration | Kubernetes | Workload deployment and management |
| Local Kubernetes | kind | Local Kubernetes cluster |
| Package management | Helm | Kubernetes deployment configuration |
| Infrastructure as Code | Terraform | Declarative infrastructure provisioning |
| Configuration management | Ansible | Infrastructure configuration and automation |
| Continuous integration | GitHub Actions | Automated verification workflows |
| Security assessment | Trivy | Vulnerability, secret and configuration assessment |
| Metrics | Prometheus | Metrics collection and monitoring |
| Visualization | Grafana | Operational data exploration |
| Log storage | Loki | Centralized log storage |
| Log collection | Grafana Alloy | Log collection and forwarding |
| Automation | Bash and Python | Validation, verification and operational tooling |
| Version control | Git and GitHub | Source management and collaboration |

---

## 9. Application and Infrastructure Components

### Java Microservices

Application functionality is organized into independently managed Java components.

Maven provides dependency management, application compilation and test execution.

The project includes automated regression verification for the Java application modules.

### PostgreSQL

PostgreSQL provides persistent relational storage for application and identity-related data.

Database initialization and configuration are managed through the repository's deployment assets.

### RabbitMQ

RabbitMQ provides the messaging infrastructure required for asynchronous communication.

Its deployment is supported by configuration management and operational validation.

### Keycloak

Keycloak centralizes identity and access management.

It establishes a common authentication foundation for protected application resources.

### Kong

Kong provides centralized API routing and gateway functionality.

This separates external API access from the internal organization of application services.

### Kubernetes

Kubernetes provides the orchestration environment for application and infrastructure workloads.

The deployment configuration includes resources such as:

- Deployments.
- Services.
- ConfigMaps.
- PersistentVolumeClaims.
- ServiceAccounts.
- Roles and RoleBindings.
- NetworkPolicies.

### Helm

Helm organizes Kubernetes deployment configuration into reusable charts and deployment profiles.

The verification process evaluates rendered manifests before deployment decisions are made.

---

## 10. Development and Implementation Journey

ConnectBridge was developed progressively rather than treating infrastructure, security and monitoring as independent afterthoughts.

### Stage 1 — Application Foundation

The initial foundation established Java application components, dependency management and business functionality.

### Stage 2 — Data and Messaging

PostgreSQL and RabbitMQ were integrated to provide persistent storage and asynchronous communication.

### Stage 3 — Identity and API Management

Keycloak and Kong established centralized authentication and controlled API access.

### Stage 4 — Containerization

Application and infrastructure components were packaged into containers.

Docker Compose supported local integration and dependency verification.

### Stage 5 — Kubernetes Deployment

The platform was organized into Kubernetes workloads, services, configuration resources and persistent storage.

### Stage 6 — Infrastructure Automation

Terraform and Ansible introduced declarative infrastructure management and repeatable configuration procedures.

### Stage 7 — Observability

Prometheus, Grafana, Loki and Alloy established the foundation for operational monitoring and centralized logging.

### Stage 8 — Security Engineering

Security assessment was integrated across application dependencies, container images, source files and infrastructure configuration.

### Stage 9 — CI/CD Verification

GitHub Actions and portable verification scripts established repeatable application and infrastructure validation workflows.

### Stage 10 — Release Evidence and Remediation

The final engineering stage focused on verification evidence, security policy enforcement, vulnerability remediation and reproducible release decisions.

Some resource-intensive observability remediation and final release verification remain deferred and are documented separately.

---

## 11. Containerization and Deployment

Docker provides a consistent packaging mechanism for application components and their runtime dependencies.

Containerization helps reduce differences between development and deployment environments.

### Docker Compose

Docker Compose supports local integration environments.

The CI-specific Compose configuration is located at:

```text
deployment/docker/compose.ci.yaml
```

It supports isolated application regression verification using PostgreSQL and RabbitMQ dependencies.

The portable CI workflow provisions the required test dependencies, executes application verification and performs scoped cleanup.

### Kubernetes Deployment

Kubernetes manages application and infrastructure workloads.

The local verification environment uses kind to provide a Kubernetes cluster suitable for development and integration testing.

Kubernetes provides mechanisms for:

- Declarative workload management.
- Container restart and recovery.
- Service discovery.
- Configuration management.
- Persistent storage.
- Network isolation.
- Role-based access control.
- Workload health evaluation.

### Helm Deployment Profiles

The infrastructure verification process evaluates seven Helm render profiles:

| Profile | Responsibility |
|---|---|
| Data | Persistent data infrastructure |
| Identity | Authentication infrastructure |
| Messaging | Message broker infrastructure |
| Application | Business application workloads |
| Gateway | API access infrastructure |
| Observability | Logging and visualization infrastructure |
| Metrics | Monitoring infrastructure |

Separating these concerns supports more controlled infrastructure management and verification.

---

## 12. Infrastructure as Code

Infrastructure as Code allows infrastructure configuration to be defined, reviewed and maintained through version-controlled files.

### Terraform

Terraform provides declarative infrastructure definitions.

Instead of relying exclusively on manual infrastructure configuration, the required infrastructure can be represented as code and subjected to validation.

Terraform configuration is maintained under:

```text
infrastructure/terraform/
```

### Ansible

Ansible supports repeatable infrastructure configuration and automation.

Its configuration and playbooks can be validated before operational execution.

### Benefits

Combining infrastructure provisioning and configuration automation supports:

- Repeatability.
- Configuration consistency.
- Version-controlled infrastructure changes.
- Improved engineering collaboration.
- Reduced manual configuration errors.
- More predictable environment reconstruction.
- Easier review of infrastructure modifications.

Infrastructure validation does not automatically establish that every possible cloud deployment has been tested.

Environment-specific configuration and operational verification remain necessary.

---

## 13. CI/CD Pipeline

ConnectBridge incorporates a continuous integration architecture that evaluates application changes, infrastructure configuration and security evidence.

The pipeline is designed around repeatable verification rather than treating successful compilation as sufficient evidence of release readiness.

![ConnectBridge CI/CD Pipeline](docs/images/ci-pipeline.png)

*Figure 2: ConnectBridge software delivery and verification pipeline, illustrating the progression from source changes through automated testing, infrastructure validation, security assessment and release decisions.*

### 13.1 Source Control

Git and GitHub provide the foundation for source management, change tracking and collaboration.

Source changes can be reviewed before being incorporated into a release.

### 13.2 CI Tooling Verification

The tooling verification stage evaluates the scripts responsible for automated validation.

This includes:

- Shell syntax checks.
- Python compilation checks.
- Automated Python regression tests.
- Verification of CI-related tooling behavior.

### 13.3 Java Application Verification

The Java regression stage evaluates application behavior using Maven and isolated infrastructure dependencies.

The portable CI workflow establishes the required test environment and executes the application regression suite.

### 13.4 Infrastructure Verification

Infrastructure verification evaluates:

- Terraform configuration.
- Ansible playbook syntax.
- Helm chart rendering.
- Kubernetes resource structure.
- Prometheus configuration.
- Prometheus rule behavior.

### 13.5 Security Verification

Security assessment evaluates relevant source files, Java dependencies and infrastructure configuration.

The broader release assessment also supports container image security verification.

### 13.6 Policy Enforcement

Security findings are evaluated against explicit policy requirements.

The policy enforcement process distinguishes between:

- Successful assessment execution.
- Acceptable findings.
- Approved and time-limited exceptions.
- Blocking findings.
- Invalid or incomplete evidence.

This distinction prevents a successful scanner execution from being incorrectly interpreted as a successful security decision.

### 13.7 Release Decisions

A release decision should depend on the required application, infrastructure, security and operational verification results.

The current GitHub Actions implementation provides automated CI verification.

Final deployment promotion and complete release acceptance require additional controlled procedures.

The workflow is located at:

```text
.github/workflows/ci.yml
```

---

## 14. DevSecOps and Security Architecture

Security is integrated into the ConnectBridge engineering process rather than being treated as an activity performed only after deployment.

### 14.1 Identity and Access Management

Keycloak provides centralized authentication and authorization capabilities.

Application access is managed through configured identities, roles and tokens.

### 14.2 Controlled API Access

Kong provides a managed API entry point.

This helps separate external application access from internal service organization.

### 14.3 Network Isolation

Kubernetes NetworkPolicies establish explicit communication boundaries between workloads.

Network isolation reduces unnecessary communication paths and supports least-privilege infrastructure design.

### 14.4 Role-Based Access Control

Kubernetes ServiceAccounts, Roles and RoleBindings provide mechanisms for restricting access to Kubernetes resources.

The objective is to grant workloads only the permissions required for their responsibilities.

### 14.5 Vulnerability Assessment

Trivy supports security assessment across relevant project assets.

The assessment scope includes:

- Application dependencies.
- Java artifacts.
- Container images.
- Source files.
- Dockerfiles.
- Terraform configuration.
- Rendered Kubernetes manifests.
- Secret detection.

### 14.6 Security Policy Enforcement

ConnectBridge uses explicit security policy evaluation to determine whether findings should block a verification or release decision.

The security tooling supports:

- Severity-based enforcement.
- Exact-match exception evaluation.
- Approval requirements.
- Review deadlines.
- Exception expiration.
- Evidence validation.
- Image identity verification.
- Fail-closed behavior for invalid evidence.

Critical findings are not treated as acceptable simply because an assessment completed successfully.

### 14.7 Evidence Integrity

Security and infrastructure verification procedures incorporate evidence integrity mechanisms such as:

- SHA-256 checksums.
- Source inventory validation.
- Report validation.
- Scanner identity verification.
- Evidence freshness checks.
- Manifest integrity verification.
- Configuration inventory reconciliation.

These controls help ensure that verification decisions are associated with the intended source and configuration.

### 14.8 Documentation Binary Coverage

The project includes architecture and pipeline diagrams stored as PNG files.

Rather than silently excluding these binary documentation assets from source coverage, the security implementation records their exact identities and creates controlled printable-text projections for assessment.

This mechanism binds the approved documentation assets to their recorded checksums.

It does not claim to inspect every possible hidden or compressed representation inside an image.

### 14.9 Security Limitations

Security assessment reduces uncertainty but does not prove that a system contains no vulnerabilities.

The current repository includes outstanding observability remediation work.

Final security approval must not be inferred from the completion of earlier application and infrastructure checks.

---

## 15. Observability and Monitoring

Distributed systems require visibility into application behavior and infrastructure health.

ConnectBridge establishes an observability architecture using complementary monitoring and logging technologies.

### Prometheus

Prometheus provides metrics collection and monitoring.

Its configuration supports evaluation of application and infrastructure metrics, monitoring targets and alerting rules.

Potential monitoring concerns include:

- Service availability.
- Request behavior.
- Application resource consumption.
- Infrastructure health.
- Messaging infrastructure health.
- Database availability.

### Grafana

Grafana provides an interface for exploring operational data through configured data sources.

It supports the investigation and visualization of application and infrastructure behavior.

### Loki

Loki provides centralized log storage.

Centralized logging helps engineers investigate failures without depending exclusively on direct access to individual application containers.

### Grafana Alloy

Grafana Alloy provides log collection and forwarding capabilities.

The ConnectBridge observability configuration emphasizes controlled log collection and restricted communication.

### Operational Benefits

The observability architecture supports:

- Faster identification of application failures.
- Investigation of infrastructure problems.
- Correlation of operational events.
- Improved troubleshooting.
- Visibility into application dependencies.
- More informed incident response.

Monitoring and logging provide complementary information. Metrics help identify when behavior changes, while logs can help explain why those changes occurred.

---

## 16. Reliability and Operational Engineering

ConnectBridge incorporates operational engineering practices intended to improve the maintainability and reliability of distributed applications.

### Workload Health

Kubernetes health and availability mechanisms provide visibility into workload readiness and deployment status.

### Dependency Readiness

The portable verification environment checks that required infrastructure dependencies are available before executing application regression tests.

### Persistent Storage

PersistentVolumeClaims provide mechanisms for retaining application data independently of individual container lifecycles.

### Configuration Validation

Infrastructure configuration is evaluated before deployment decisions.

Rendered Kubernetes manifests are subjected to structural validation and strict server-side dry-run checks.

### Deployment Ownership

Kubernetes server-side apply ownership conflicts are distinguished from structural validation failures.

Where appropriate, the verification procedure can evaluate a strict forced-conflict dry run without performing a live deployment mutation.

Successful dry-run validation does not establish that the live deployment has been reconciled with the rendered configuration.

### Evidence-Based Operations

Operational decisions are supported by recorded verification evidence rather than assumptions based solely on container availability.

---

## 17. Repository Structure

The following is a simplified view of the main project areas.

```text
connectbridge/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── database/
│
├── deployment/
│   ├── docker/
│   │   └── compose.ci.yaml
│   └── helm/
│       └── connectbridge/
│
├── docs/
│   ├── images/
│   │   ├── architecture.png
│   │   └── ci-pipeline.png
│   ├── deferred-verification.md
│   └── phase-14-verification.md
│
├── gateway/
│
├── identity/
│
├── infrastructure/
│   └── terraform/
│
├── messaging/
│
├── observability/
│
├── scripts/
│   └── ci/
│       ├── assess-configuration.sh
│       ├── assess-security.sh
│       ├── configuration-gate.py
│       ├── helm_evidence.py
│       ├── java-verify.sh
│       ├── provision-configuration-tools.sh
│       ├── provision-infrastructure-tools.sh
│       ├── provision-security-tools.sh
│       ├── run-infrastructure-ci.sh
│       ├── run-portable-ci.sh
│       ├── run-security-ci.sh
│       ├── security-gate.py
│       ├── validate-helm.sh
│       ├── validate-infrastructure.sh
│       ├── validate-kubernetes-api.sh
│       ├── validate-native-infrastructure.sh
│       └── validate-prometheus.sh
│
├── security/
│   └── trivy/
│       ├── assess.py
│       ├── gate.py
│       ├── policy.json
│       ├── source_binary.py
│       └── remediation/
│           └── alloy/
│               ├── alloy-v1.22.1.patch
│               ├── SHA256SUMS
│               ├── toolchain.txt
│               └── upstream-commit.txt
│
├── services/
│   └── pom.xml
│
├── .gitattributes
├── .gitignore
└── README.md
```

Temporary build environments, local verification evidence and sensitive runtime configuration are not intended to be committed indiscriminately to the repository.

---

## 18. Getting Started

### 18.1 Clone the Repository

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git

cd connectbridge
```

### 18.2 General Prerequisites

The required tools depend on which part of the project is being evaluated.

The complete engineering environment includes:

- Linux.
- Git.
- Java 21.
- Maven.
- Python 3.
- Docker.
- Docker Compose.
- Docker Buildx.
- Kubernetes CLI (kubectl).
- kind.
- Helm.
- Terraform.
- Ansible.
- Trivy.
- Prometheus tooling.

The Alloy remediation workflow additionally requires the specified Go and Node.js toolchains and native build dependencies.

### 18.3 Recommended Hardware

For resource-intensive compilation, container assessment and complete integration verification, the following configuration is recommended:

| Resource | Recommended configuration |
|---|---|
| Operating system | Linux x86_64 |
| CPU | 8 cores or more |
| RAM | 32 GB or more |
| Available storage | At least 100 GB SSD |
| Container runtime | Docker with Compose and Buildx |
| Network | Reliable internet connection |

These are recommended resources rather than guaranteed minimum requirements.

Individual application or infrastructure checks may require considerably fewer resources.

### 18.4 Verify the Development Environment

```bash
git --version

java -version

mvn -version

python3 --version

docker --version

docker compose version

kubectl version --client

kind version

helm version

terraform version

ansible --version

trivy --version
```

Install the required tool versions before executing the corresponding verification procedures.

### 18.5 Run Portable Application Verification

```bash
bash scripts/ci/run-portable-ci.sh
```

This workflow establishes isolated test dependencies and executes the Java application regression process.

Docker must be available, and sufficient memory and storage must be present.

### 18.6 Run Java Verification

With the required application test dependencies already configured and available:

```bash
bash scripts/ci/java-verify.sh
```

The portable CI workflow is generally preferable when a reproducible dependency environment is required.

### 18.7 Run Security Verification

After provisioning the required scanner and security databases:

```bash
bash scripts/ci/run-security-ci.sh
```

Security verification may fail if required evidence is invalid, databases are stale or policy requirements are not satisfied.

### 18.8 Run Infrastructure Verification

After installing the required infrastructure and configuration assessment tools:

```bash
bash scripts/ci/run-infrastructure-ci.sh
```

This workflow evaluates infrastructure configuration, Helm rendering, Prometheus configuration and configuration security policy.

Outstanding security policy review requirements may prevent successful enforcement.

### 18.9 Inspect the Kubernetes Environment

For an existing, correctly configured ConnectBridge Kubernetes cluster:

```bash
kubectl config current-context

kubectl get nodes

kubectl get namespaces

kubectl get deployments -A

kubectl get pods -A

kubectl get services -A

kubectl get pvc -A

kubectl get networkpolicies -A
```

Confirm that the selected Kubernetes context is the intended environment before executing operational commands.

### 18.10 Deployment Considerations

The repository contains deployment configuration and verification tooling.

A complete deployment requires appropriate environment-specific configuration, credentials, image availability, infrastructure prerequisites and security approval.

Do not assume that cloning the repository alone creates a running Kubernetes environment.

---

## 19. Testing and Verification

ConnectBridge incorporates several verification layers.

The following results summarize successful checks recorded during earlier local development and verification stages.

They do not represent a fresh acceptance result for every subsequent source modification.

| Verification area | Previously recorded result |
|---|---|
| Java application regression | 94 tests passed |
| Portable Python verification | 61 tests passed |
| Shared security verification | 68 tests passed |
| Combined Python verification | 129 tests passed |
| Combined Java and Python suites | 223 tests passed |
| Helm render profiles | 7 validated |
| Rendered Kubernetes resources | 104 validated |
| Strict Kubernetes API validation | 7 profiles passed |
| Terraform configuration | Validation passed |
| Ansible configuration | Syntax validation passed |
| Prometheus scrape jobs | 10 validated |
| Prometheus rules | 9 validated |
| Prometheus rule test scenarios | 9 passed |
| Prometheus rule assertions | 37 passed |
| Source security assessment | Previously passed |
| Java security assessment | Previously passed |
| Documentation binary coverage | Previously passed |
| Targeted Alloy HTTP compatibility tests | Previously passed |
| Remaining Alloy regression packages | Deferred |
| Final Alloy binary acceptance | Pending |
| Final Alloy container acceptance | Pending |
| Grafana vulnerability remediation | Outstanding |
| Complete release security acceptance | Pending |
| Final hosted GitHub Actions verification | Not yet established |

### Why Verification Is Separated into Layers

Different verification procedures answer different engineering questions.

Application tests evaluate business logic.

Infrastructure validation evaluates configuration correctness.

Security assessment identifies potential vulnerabilities and policy violations.

Operational checks evaluate the behavior and availability of deployed components.

Release acceptance combines the required evidence into a controlled decision.

Passing one verification layer does not automatically establish that every other layer has passed.

---

## 20. Engineering Challenges and Solutions

ConnectBridge involved several practical engineering challenges encountered when integrating application development, infrastructure and security.

### Challenge 1 — Environment Consistency

Application verification required consistent access to PostgreSQL and RabbitMQ.

**Approach:** Implement isolated Docker Compose integration environments, dependency readiness checks and controlled test fixtures.

### Challenge 2 — Kubernetes Configuration Validation

Rendered Kubernetes resources needed to be evaluated without unintentionally modifying the live cluster.

**Approach:** Implement strict server-side dry-run validation and distinguish field ownership conflicts from invalid resource configuration.

### Challenge 3 — Security Evidence Reliability

A scanner completing successfully does not necessarily mean that its findings are acceptable or that the evidence is complete.

**Approach:** Separate assessment execution from policy enforcement and validate report integrity, source coverage, scanner identity and evidence freshness.

### Challenge 4 — Infrastructure Configuration Coverage

Infrastructure configuration exists across multiple technologies and file formats.

**Approach:** Establish explicit configuration inventories covering rendered Helm manifests, Terraform files and Dockerfiles.

### Challenge 5 — Binary Documentation Assets

Architecture diagrams introduced binary files that could not be assessed through the ordinary text-source coverage mechanism.

**Approach:** Implement exact checksum-bound binary documentation coverage with controlled printable-text projections.

### Challenge 6 — Dependency Compatibility

Security-related dependency upgrades introduced compatibility changes in the Grafana Alloy HTTP configuration API.

**Approach:** Update affected configuration conversions and regression expectations while preserving legacy keepalive behavior.

The remediation source changes are preserved as a portable patch.

Complete regression and binary acceptance remain pending.

### Challenge 7 — Hardware Resource Limitations

Large Go dependency graphs, container builds and security assessments placed significant demands on the local development computer.

**Approach:** Preserve the remediation source, exact upstream revision, toolchain requirements and deferred verification procedures so development can resume on a more capable computer.

### Challenge 8 — Security Exception Governance

Previously accepted security findings required explicit review and expiration controls.

**Approach:** Maintain time-limited security exceptions and prevent overdue approvals from being treated as automatically renewed.

Outstanding exception reviews and vulnerability remediation remain part of final release acceptance.

---

## 21. Security Remediation and Deferred Verification

The remaining observability remediation work has been preserved to support continuation on another development computer.

### Alloy Remediation

The Alloy remediation source includes:

- Updated security-related Go dependencies.
- HTTP keepalive configuration compatibility changes.
- Datadog exporter compatibility changes.
- Splunk HEC exporter compatibility changes.
- Updated exporter and receiver regression expectations.
- Additional targeted regression tests.

The portable remediation assets are located at:

```text
security/trivy/remediation/alloy/
```

| File | Purpose |
|---|---|
| `alloy-v1.22.1.patch` | Preserved remediation source modifications |
| `upstream-commit.txt` | Exact upstream source revision |
| `toolchain.txt` | Required build toolchain and dependency versions |
| `SHA256SUMS` | Remediation file integrity checks |

The patch is not a verified replacement container image.

It must undergo the remaining regression, compilation, vulnerability assessment and runtime acceptance procedures.

### Grafana Remediation

Remaining Grafana security findings require further investigation and remediation.

The required work includes candidate image assessment, bundled component verification, runtime functionality checks and release security evaluation.

### Release Acceptance

Final acceptance requires:

- Successful remaining Alloy regression tests.
- Successful Alloy binary compilation.
- Binary vulnerability assessment.
- Candidate container construction and assessment.
- Grafana vulnerability remediation.
- Verified image identity and build provenance.
- Controlled image promotion.
- Deployment reconciliation.
- Runtime and observability verification.
- Complete release security assessment.
- Fresh application and infrastructure verification.
- Hosted CI verification for the final revision.

Security controls must not be bypassed to obtain an artificial successful result.

See the complete handover document:

[Deferred Technical Verification](docs/deferred-verification.md)

---

## 22. Resuming Development on Another Computer

The repository preserves the source changes required to continue Alloy remediation without manually recreating the previous source modifications.

### Step 1 — Clone ConnectBridge

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git

cd connectbridge

ROOT="$(pwd -P)"
PATCH="$ROOT/security/trivy/remediation/alloy"
```

### Step 2 — Verify Remediation Files

```bash
(
    cd "$PATCH"
    sha256sum -c SHA256SUMS
)
```

All recorded checksums must pass.

### Step 3 — Review the Required Toolchain

```bash
cat "$PATCH/toolchain.txt"
```

The recorded remediation environment uses:

| Component | Version |
|---|---|
| Grafana Alloy | v1.22.1 |
| Go | 1.27.5 |
| Node.js | 24.16.0 |
| npm | 11.13.0 |
| configgrpc | v1.71.0 |
| confighttp | v1.71.0 |
| golang.org/x/net | v0.64.0 |
| golang.org/x/crypto | v0.60.0 |

Install the required toolchain and native build dependencies before continuing.

### Step 4 — Clone the Upstream Alloy Source

```bash
mkdir -p "$HOME/connectbridge-build"

cd "$HOME/connectbridge-build"

git clone \
    --branch v1.22.1 \
    --single-branch \
    https://github.com/grafana/alloy.git

cd alloy
```

### Step 5 — Verify the Upstream Revision

```bash
test "$(git rev-parse HEAD)" = \
    "$(cat "$PATCH/upstream-commit.txt")"
```

The expected upstream revision is:

```text
0fa97b293b92927a6003e28ad6643b4ad3cf614f
```

Do not apply the patch to an unrelated upstream revision.

### Step 6 — Apply the Preserved Remediation

```bash
git apply --check "$PATCH/alloy-v1.22.1.patch"

git apply "$PATCH/alloy-v1.22.1.patch"

git diff --check
```

### Step 7 — Verify Go Dependencies

```bash
go version

go mod verify

(
    cd collector
    go mod verify
)
```

### Step 8 — Prepare Build Assets

Follow the upstream Alloy build requirements for:

- UI dependency installation.
- UI generation.
- Required Beyla assets.
- Native development libraries.
- Appropriate release build configuration.

Use a build environment compatible with the intended container runtime.

Configure Go temporary storage on a filesystem with sufficient available capacity.

### Step 9 — Execute Regression Verification

```bash
go test -p 2 -count=1 -timeout=30m \
    ./internal/component/otelcol \
    ./internal/component/otelcol/exporter/datadog/config \
    ./internal/component/otelcol/exporter/splunkhec/config \
    ./internal/component/otelcol/exporter/datadog \
    ./internal/component/otelcol/exporter/faro \
    ./internal/component/otelcol/exporter/otlphttp \
    ./internal/component/otelcol/exporter/splunkhec \
    ./internal/component/otelcol/receiver/faro \
    ./internal/component/otelcol/receiver/influxdb \
    ./internal/component/otelcol/receiver/otlp \
    ./internal/component/otelcol/receiver/splunkhec \
    ./internal/component/otelcol/receiver/zipkin
```

Resolve any remaining failures before accepting the candidate binary.

### Step 10 — Continue Release Verification

After regression verification, follow the upstream build procedure and the remaining acceptance requirements in:

[Deferred Technical Verification](docs/deferred-verification.md)

The preserved source patch avoids repeating the completed source editing work.

It does not eliminate the need for compilation, testing or security verification.

---

## 23. Engineering Principles

The development of ConnectBridge emphasizes several engineering principles.

### Separation of Concerns

Application services, identity management, messaging, persistence and infrastructure operations are organized around distinct responsibilities.

### Automation First

Repeatable engineering activities are represented through scripts, infrastructure configuration and CI workflows wherever practical.

### Infrastructure as Code

Infrastructure configuration is maintained as version-controlled code.

### Security by Design

Security assessment, access control, network isolation and release policy are incorporated into the engineering process.

### Least Privilege

Services and infrastructure components should receive only the permissions and communication access required for their responsibilities.

### Observability by Design

Operational visibility is treated as an essential component of distributed application architecture.

### Reproducibility

Toolchain versions, source revisions, configuration inventories and remediation assets are preserved to support repeatable verification.

### Fail-Closed Verification

Incomplete, invalid or unacceptable security evidence should prevent approval rather than being silently ignored.

### Evidence-Based Release Decisions

Release decisions should be based on validated application, infrastructure, security and operational evidence.

### Honest Engineering Documentation

Completed implementation, previously successful verification and outstanding work are documented separately.

A successful build or deployment must not be represented as proof of complete security or production readiness.

---

## 24. Skills Demonstrated

ConnectBridge demonstrates practical experience across several engineering disciplines.

### Software Engineering

- Java application development.
- Microservices architecture.
- Maven build management.
- Application dependency management.
- Automated regression verification.
- Relational data integration.
- Asynchronous service communication.

### DevOps Engineering

- Docker containerization.
- Docker Compose integration environments.
- Kubernetes orchestration.
- Helm deployment configuration.
- GitHub Actions automation.
- CI workflow implementation.
- Build and dependency automation.
- Environment readiness validation.

### Cloud and Infrastructure Engineering

- Infrastructure as Code.
- Terraform configuration.
- Ansible automation.
- Kubernetes resource management.
- Persistent storage.
- Service discovery.
- Infrastructure configuration validation.

### DevSecOps Engineering

- Vulnerability assessment.
- Secret detection.
- Infrastructure misconfiguration assessment.
- Security policy enforcement.
- Security exception governance.
- Scanner and evidence integrity.
- Software supply chain verification.
- Dependency vulnerability remediation.
- Network isolation.
- Role-based access control.

### Platform Engineering

- Reusable deployment configuration.
- Standardized verification workflows.
- Shared identity infrastructure.
- Centralized API access.
- Reproducible development environments.
- Operational tooling.
- Engineering documentation.

### Site Reliability Engineering

- Workload availability evaluation.
- Dependency readiness.
- Monitoring configuration.
- Centralized logging.
- Operational troubleshooting.
- Evidence-based acceptance.
- Configuration drift awareness.
- Reliability-oriented deployment practices.

---

## 25. Future Improvements

ConnectBridge provides a foundation for additional engineering development.

Potential future improvements include:

- Completion of Alloy and Grafana vulnerability remediation.
- Full release security acceptance.
- Automated candidate image build and promotion workflows.
- Software Bill of Materials generation and publication.
- Expanded artifact signing and provenance verification.
- GitOps-based deployment management.
- Cloud-specific infrastructure deployment.
- Advanced secrets management.
- Distributed tracing.
- Expanded service-level objectives.
- Automated incident response procedures.
- Load and performance testing.
- Chaos engineering.
- Backup and disaster recovery verification.
- Multi-environment deployment management.
- Expanded end-to-end business workflow testing.
- Cost and resource optimization.
- Developer self-service deployment capabilities.

These improvements represent future development opportunities and are not claims of existing functionality.

---

## 26. Project Documentation

Additional project documentation is maintained within the repository.

| Document | Description |
|---|---|
| [System Architecture](docs/images/architecture.png) | Visual representation of the system architecture |
| [CI/CD Pipeline](docs/images/ci-pipeline.png) | Visual representation of the software delivery and verification pipeline |
| [Phase 14 Verification](docs/phase-14-verification.md) | Infrastructure, security and CI verification documentation |
| [Deferred Technical Verification](docs/deferred-verification.md) | Outstanding verification and continuation requirements |
| [Alloy Remediation](security/trivy/remediation/alloy/) | Preserved remediation source and toolchain requirements |
| [Security Policy](security/trivy/policy.json) | Security policy and exception requirements |
| [GitHub Actions Workflow](.github/workflows/ci.yml) | Automated CI verification configuration |

---

## 27. Contributing

Contributions, technical reviews and constructive feedback are welcome.

A recommended contribution workflow is:

1. Fork the repository.
2. Create a feature or correction branch.
3. Implement the proposed changes.
4. Execute the relevant application, infrastructure and security checks.
5. Document the changes and any verification limitations.
6. Submit a pull request for review.

Example:

```bash
git checkout -b feature/improvement
```

Contributions should preserve the project's security controls and verification requirements.

Do not commit credentials, private keys, kubeconfig files, sensitive runtime evidence or unnecessary build artifacts.

---

## 28. Author

### ConnectBridge Project

Developed as a comprehensive practical engineering project exploring the integration of:

- Software Engineering.
- DevOps Engineering.
- DevSecOps Engineering.
- Cloud Infrastructure.
- Platform Engineering.
- Site Reliability Engineering.

GitHub:

[komolafetemitope14](https://github.com/komolafetemitope14)

Project repository:

[ConnectBridge](https://github.com/komolafetemitope14/connectbridge)

---

## 29. Conclusion

ConnectBridge demonstrates that modern software engineering extends beyond writing application code.

A distributed application also requires reliable infrastructure, controlled communication, identity management, automated verification, security assessment, operational visibility and maintainable deployment procedures.

By integrating Java microservices, PostgreSQL, RabbitMQ, Keycloak, Kong, Docker, Kubernetes, Helm, Terraform, Ansible, GitHub Actions, Trivy, Prometheus, Grafana, Loki and Grafana Alloy, ConnectBridge establishes a practical foundation for understanding the complete lifecycle of a cloud-native application.

The project reflects the importance of automation, security, reproducibility and evidence-based engineering decisions.

Its documented implementation, verification tooling and preserved remediation assets provide a foundation for continued development and future release acceptance.

---

### Build. Automate. Secure. Observe. Improve.

**ConnectBridge — Connecting application development, infrastructure, security and operations.**

If you find this project useful, consider giving the repository a star.
