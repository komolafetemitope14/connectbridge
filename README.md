# ConnectBridge

## Secure Enterprise Middleware and API Integration Platform

![Status](https://img.shields.io/badge/Status-Active_Development-orange)
![Progress](https://img.shields.io/badge/Progress-72.22%25-blue)
![Java](https://img.shields.io/badge/Java-21-red)
![Spring Boot](https://img.shields.io/badge/Spring_Boot-4.1.3-green)
![Kubernetes](https://img.shields.io/badge/Kubernetes-1.37.0-326CE5)
![Docker](https://img.shields.io/badge/Docker-Enabled-2496ED)
![Helm](https://img.shields.io/badge/Helm-4.3.2-0F1689)
![Tests](https://img.shields.io/badge/Java_Tests-93_Passed-brightgreen)
![Infrastructure](https://img.shields.io/badge/Infrastructure-Local-success)

**Latest Completed Phase:** Phase 12 — Consolidated Trivy Security Scanning

**Overall Progress:** 72.22%

**Last Updated:** December 8, 2026

---

## Table of Contents

- [Overview](#overview)
- [Project Objectives](#project-objectives)
- [Business Use Case](#business-use-case)
- [System Architecture](#system-architecture)
- [Transaction Processing Workflow](#transaction-processing-workflow)
- [Technology Stack](#technology-stack)
- [Implemented Capabilities](#implemented-capabilities)
- [Infrastructure Architecture](#infrastructure-architecture)
- [Kubernetes Deployment](#kubernetes-deployment)
- [API Overview](#api-overview)
- [Database Architecture](#database-architecture)
- [Messaging Architecture](#messaging-architecture)
- [Security Architecture](#security-architecture)
- [Reliability Engineering](#reliability-engineering)
- [Validation Results](#validation-results)
- [Resource Efficiency](#resource-efficiency)
- [Project Structure](#project-structure)
- [Development Environment](#development-environment)
- [Getting Started](#getting-started)
- [Implementation Roadmap](#implementation-roadmap)
- [Documentation](#documentation)
- [Current Limitations](#current-limitations)
- [Engineering Focus](#engineering-focus)
- [Author](#author)
- [License](#license)

---

## Overview

ConnectBridge is a secure enterprise middleware and API integration
platform designed to demonstrate reliable communication between
independent business applications.

The platform integrates simulated Customer Relationship Management
(CRM), Inventory and Billing systems through a centralized middleware
layer built with Java, Spring Boot and Apache Camel.

It combines synchronous REST API communication, asynchronous
event-driven messaging, identity management, API traffic control,
persistent storage, infrastructure automation and Kubernetes
application deployment.

ConnectBridge is designed around practical enterprise engineering
principles, including security, scalability considerations,
maintainability, operational reliability and reproducible
infrastructure.

The entire platform operates within a local Linux environment without
requiring a public cloud provider.

---

## Project Objectives

The primary objectives of ConnectBridge are to:

- Integrate independent enterprise applications through a secure
  middleware platform.
- Implement synchronous and asynchronous communication patterns.
- Reduce direct coupling between business applications.
- Centralize API routing and traffic management.
- Enforce authentication and role-based authorization.
- Implement reliable transaction processing.
- Prevent duplicate business transactions.
- Provide persistent and recoverable application state.
- Automate infrastructure provisioning and configuration.
- Deploy containerized applications using Kubernetes and Helm.
- Implement vulnerability management and security validation.
- Establish centralized logging and operational visibility.
- Automate build and testing workflows.
- Validate application behavior under controlled failure conditions.
- Demonstrate practical DevOps and Site Reliability Engineering
  capabilities.

---

## Business Use Case

ConnectBridge simulates an enterprise order-processing environment
where multiple independent business applications must collaborate
to complete a customer transaction.

### Enterprise Applications

| Application | Responsibility |
|---|---|
| CRM | Customer information and eligibility validation |
| Inventory | Product availability and authoritative pricing |
| Billing | Invoice generation and billing transaction management |
| Middleware | Integration, validation, orchestration and transaction coordination |

An authenticated enterprise client submits an order through the API
Gateway.

The middleware validates the request, verifies customer eligibility,
checks product availability, calculates the authoritative transaction
value and initiates asynchronous billing.

The completed transaction is persisted and made available through
an authenticated order-status API.

This architecture demonstrates how enterprise systems can exchange
information without requiring direct point-to-point integration
between every application.

---

## System Architecture

The following diagram represents the implemented local Kubernetes
architecture and the remaining planned platform capabilities.

```mermaid
flowchart TD
    Client["Enterprise API Client"]

    subgraph Host["Local Linux Workstation"]
        subgraph Cluster["Kind Kubernetes Cluster"]

            subgraph Gateway["connectbridge-gateway"]
                Kong["Kong API Gateway"]
            end

            subgraph Identity["connectbridge-identity"]
                KC["Keycloak Identity Provider"]
                IDB[("Identity PostgreSQL")]
                KC --> IDB
            end

            subgraph Application["connectbridge-app"]
                MW["Middleware - Spring Boot and Apache Camel"]
                CRM["CRM Service"]
                INV["Inventory Service"]
                BILL["Billing Service"]
                AUD[("Persistent Replay Audit Journal")]
            end

            subgraph Messaging["connectbridge-messaging"]
                MQ["RabbitMQ Message Broker"]
                DLQ["Retry and Dead Letter Queues"]
                MQ --> DLQ
            end

            subgraph Data["connectbridge-data"]
                PG[("PostgreSQL - Four Logical Databases")]
            end

            Kong --> MW
            MW -->|"Customer eligibility"| CRM
            MW -->|"Availability and pricing"| INV

            MW <-->|"Billing events"| MQ
            MQ <-->|"Requests and results"| BILL

            MW --> PG
            CRM --> PG
            INV --> PG
            BILL --> PG

            MW --> AUD

            MW -.->|"Machine tokens and JWKS"| KC
            CRM -.->|"JWKS"| KC
            INV -.->|"JWKS"| KC
            BILL -.->|"JWKS"| KC
        end
    end

    Client -->|"OAuth 2.0 and PKCE"| KC
    Client -->|"Bearer JWT"| Kong

    TF["Terraform"] -.-> Host
    AN["Ansible"] -.-> Host
    HELM["Helm"] -.-> Cluster

    TRIVY["Trivy - Local Released-Lock Security Gate"] -.-> Cluster

    Cluster --> ALLOY["Grafana Alloy - Application Logs"]
    ALLOY --> LOKI["Grafana Loki - Persistent Log Storage"]
    LOKI --> GRAFANA["Grafana - Authenticated Log Exploration"]

    CI["GitHub Actions - Planned"] -.-> HELM

    classDef application fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef identity fill:#ede9fe,stroke:#7c3aed,color:#2e1065
    classDef messaging fill:#fef3c7,stroke:#d97706,color:#451a03
    classDef infrastructure fill:#ccfbf1,stroke:#0d9488,color:#134e4a
    classDef planned stroke-dasharray:5 5

    class MW,CRM,INV,BILL application
    class KC,IDB identity
    class MQ,DLQ messaging
    class Kong,PG,TF,AN,HELM infrastructure
    class ALLOY,LOKI,GRAFANA,CI,TRIVY planned
```

Client access is provided through local port forwarding.
The architecture does not require publicly exposed cloud endpoints.

Dashed planned components represent capabilities that remain under
development.

---

## Transaction Processing Workflow

```mermaid
sequenceDiagram
    participant C as Enterprise Client
    participant K as Keycloak
    participant G as Kong
    participant M as Middleware
    participant CRM as CRM
    participant I as Inventory
    participant P as PostgreSQL
    participant R as RabbitMQ
    participant B as Billing

    C->>K: Authenticate using OAuth 2.0 PKCE
    K-->>C: Access token
    C->>G: Submit order with JWT and idempotency key
    G->>M: Forward permitted request
    M->>M: Validate JWT, permissions and request
    M->>CRM: Verify customer eligibility
    CRM-->>M: Customer validation result
    M->>I: Verify availability and pricing
    I-->>M: Authoritative product information
    M->>P: Persist order and transactional outbox
    M-->>G: HTTP 202 Accepted
    G-->>C: Order ID and pending status
    M->>R: Publish billing request
    R->>B: Deliver billing event
    B->>P: Persist invoice and result outbox
    B->>R: Publish billing result
    R->>M: Deliver billing result
    M->>P: Update order to COMPLETED
    C->>G: Retrieve order status
    G->>M: Forward authenticated request
    M->>P: Retrieve authorized order
    M-->>G: Completed order and invoice reference
    G-->>C: HTTP 200 OK
```

### Transaction Lifecycle

1. The client authenticates through Keycloak.
2. Kong applies API routing and traffic controls.
3. Middleware validates the access token and permissions.
4. CRM validates customer eligibility.
5. Inventory validates product availability and pricing.
6. Middleware persists the order and transactional outbox event.
7. RabbitMQ delivers the asynchronous billing request.
8. Billing generates and persists an invoice.
9. Billing publishes the transaction result.
10. Middleware updates the order status.
11. The authorized client retrieves the completed transaction.

---

## Technology Stack

| Category | Technology | Status |
|---|---|---|
| Programming Language | Java 21 | Implemented |
| Application Framework | Spring Boot 4.1.3 | Implemented |
| Enterprise Middleware | Apache Camel 4.22.3 | Implemented |
| API Gateway | Kong OSS 3.9.5 | Implemented |
| Identity Management | Keycloak 26.8.2 | Implemented |
| Message Broker | RabbitMQ 4.4.1 | Implemented |
| Database | PostgreSQL 18 | Implemented |
| Database Migrations | Flyway | Implemented |
| Authentication | OAuth 2.0 and OpenID Connect | Implemented |
| Authorization | Spring Security and RBAC | Implemented |
| Containerization | Docker | Implemented |
| Local Development | Docker Compose | Implemented |
| Container Orchestration | Kubernetes | Implemented |
| Local Kubernetes | Kind | Implemented |
| Infrastructure as Code | Terraform | Implemented |
| Configuration Management | Ansible | Implemented |
| Kubernetes Packaging | Helm | Implemented |
| Security Scanning | Trivy | Implemented with a local release gate |
| Log Collection | Grafana Alloy | Implemented for the four application containers |
| Centralized Logging | Grafana Loki | Implemented with local persistent storage |
| Log Exploration | Grafana | Implemented through a provisioned Loki datasource |
| Operational Dashboards | Grafana | Planned |
| Build Management | Maven | Implemented |
| Continuous Integration | GitHub Actions | Planned |
| Version Control | Git and GitHub | Implemented |

---

## Implemented Capabilities

### Application Engineering

- Four independently deployable Spring Boot services.
- RESTful API communication.
- Shared HTTP and messaging support libraries.
- Request and business validation.
- Standardized API error responses.
- Database schema management using Flyway.
- Structured JSON application logging.
- Correlation identifier propagation.
- Graceful application shutdown.
- Liveness and readiness endpoints.

### Enterprise Integration

- Apache Camel integration routes.
- Request-reply integration patterns.
- Content-based routing.
- Message enrichment.
- JSON and XML transformation.
- Secure XML processing.
- Bounded retry mechanisms.
- Dependency failure handling.
- Authoritative transaction pricing.

### Event-Driven Architecture

- RabbitMQ asynchronous messaging.
- Durable exchanges and queues.
- Quorum queues.
- Transactional outbox pattern.
- Consumer deduplication.
- Publisher confirmation and routability checks.
- Retry queues and dead-letter queues.
- Authorized message replay.
- Persistent replay audit records.
- Idempotent invoice generation.

### Identity and API Management

- Keycloak identity management.
- OAuth 2.0 authorization code flow with PKCE.
- Machine-to-machine client credentials.
- JWT signature and audience validation.
- Role-based authorization.
- Order ownership enforcement.
- Kong API Gateway.
- API route allowlisting.
- Request size restrictions.
- Rate limiting.
- Correlation header handling.
- Bounded gateway timeouts.

---

## Infrastructure Architecture

ConnectBridge uses locally hosted infrastructure.

```mermaid
flowchart TD
    HOST["Ubuntu Linux Workstation"]
    DOCKER["Docker Engine"]
    TF["Terraform Infrastructure Provisioning"]
    AN["Ansible Configuration Management"]
    COMPOSE["Docker Compose Development Environment"]
    KIND["Kind Kubernetes Cluster"]
    HELM["Helm Release Management"]
    APP["ConnectBridge Application Workloads"]
    STORAGE[("Persistent Storage")]

    HOST --> DOCKER
    TF --> DOCKER
    AN --> HOST
    DOCKER --> COMPOSE
    DOCKER --> KIND
    KIND --> HELM
    HELM --> APP
    APP --> STORAGE
```

### Terraform

Terraform manages selected local Docker infrastructure resources.

Implemented capabilities include:

- Declarative Docker network provisioning.
- Persistent Docker volume provisioning.
- Infrastructure state management.
- Infrastructure drift detection.
- Controlled infrastructure recovery.
- Repeatable provisioning.

Managed resources:

- Network: `connectbridge-dev`
- Volume: `connectbridge-dev-data`

See the [Terraform documentation](infrastructure/terraform/README.md).

### Ansible

Ansible provides repeatable environment configuration and validation.

Implemented capabilities include:

- Host environment validation.
- Docker environment validation.
- Role-based configuration management.
- Project runtime configuration.
- Configuration drift detection and recovery.
- Idempotency verification.
- Automated environment acceptance testing.

See the [Ansible documentation](infrastructure/ansible/README.md).

### Docker

Docker provides the container runtime environment for application
development and the local Kubernetes cluster.

The platform uses:

- Version-controlled Dockerfiles.
- Pinned container image references.
- Non-root application containers.
- Resource constraints.
- Container health checks.
- Persistent volumes.
- Restricted service exposure.
- Docker Compose deployment configurations.

### Kubernetes

Kind provides a local Kubernetes cluster for application deployment
and infrastructure validation.

| Component | Configuration |
|---|---|
| Cluster Name | connectbridge |
| Kubernetes Version | 1.37.0 |
| Kind Version | 0.33.0 |
| Cluster Topology | Single-node development cluster |
| Container Runtime | containerd |
| Networking | Kindnet and kube-proxy |
| DNS | CoreDNS |
| Storage | Local Path Provisioner |
| API Exposure | Local loopback interface |
| Kubernetes Context | kind-connectbridge |

See the [Kubernetes documentation](infrastructure/kind/README.md).

---

## Kubernetes Deployment

ConnectBridge has been successfully deployed to the local Kubernetes
cluster using Helm.

The current deployment uses five independent Helm releases and
nine application and infrastructure workloads.

### Namespace Architecture

| Namespace | Responsibility |
|---|---|
| connectbridge-app | Middleware, CRM, Inventory and Billing |
| connectbridge-data | Application PostgreSQL |
| connectbridge-identity | Keycloak and identity PostgreSQL |
| connectbridge-messaging | RabbitMQ |
| connectbridge-gateway | Kong API Gateway |
| connectbridge-observability | Grafana Alloy, Loki and Grafana |

### Helm Releases

| Release | Responsibility |
|---|---|
| connectbridge-data | Application database deployment |
| connectbridge-identity | Identity management deployment |
| connectbridge-messaging | Messaging infrastructure |
| connectbridge-app | Business application deployment |
| connectbridge-gateway | API Gateway deployment |

### Deployed Workloads

| Workload | Purpose |
|---|---|
| Middleware | Enterprise integration and orchestration |
| CRM | Customer eligibility |
| Inventory | Product availability and pricing |
| Billing | Invoice generation |
| PostgreSQL | Application data persistence |
| Identity PostgreSQL | Identity data persistence |
| Keycloak | Authentication and authorization |
| RabbitMQ | Asynchronous messaging |
| Kong | API traffic management |

### Persistent Storage

Four persistent volume claims provide storage for:

- Application PostgreSQL data.
- Identity PostgreSQL data.
- RabbitMQ durable messaging data.
- Middleware replay audit records.

### Deployment Controls

- Namespace-scoped deployments.
- Kubernetes ClusterIP Services.
- NetworkPolicy enforcement.
- Startup, readiness and liveness probes.
- CPU and memory resource requests and limits.
- Restricted ServiceAccount permissions.
- Container security contexts.
- Locked container image identities.
- External Secret provisioning.
- Persistent volume management.

### Current Deployment Status

The Phase 12 release checkpoint verified the following on the local Kind cluster:

- Nine healthy ConnectBridge workloads.
- Nine healthy Kubernetes system Pods.
- Five deployed Helm releases.
- Four preserved persistent volume bindings.
- Eight verified locked container images.
- Fourteen permitted network paths.
- Five denied network paths.
- Successful authenticated end-to-end transaction processing.
- Successful asynchronous invoice generation.
- Persistent data retention during workload replacement.
- Controlled Middleware outage and recovery.

The deployed Helm revisions are data 1, identity 5, messaging 4,
application 7 and gateway 2. Seven hardened images were promoted in
Assignment C. The data release and both database workloads retain the same
verified PostgreSQL image. [Phase 12 verification](docs/phase-12-verification.md)

Phase 11 Assignment C verified a controlled Middleware Helm upgrade from revision 4
to revision 5, then restored revision 4's configuration as revision 6.
The Recreate deployment strategy caused brief Middleware downtime during
Pod replacement.

See the [Phase 11 verification report](docs/phase-11-verification.md).

---

## API Overview

The platform provides REST APIs for enterprise transaction processing
and authorized operational activities.

### External Business APIs

| Method | Endpoint | Responsibility |
|---|---|---|
| POST | /api/v1/orders | Submit an order |
| GET | /api/v1/orders/{orderId} | Retrieve an authorized order |

External business API requests are routed through Kong.

### Internal Service APIs

| Method | Endpoint | Responsibility |
|---|---|---|
| GET | /api/v1/customers/{customerId} | Retrieve customer information |
| GET | /api/v1/products/{productId} | Retrieve product information |
| POST | /api/v1/inventory/check | Validate availability and pricing |
| GET | /api/v1/invoices/{invoiceId} | Retrieve authorized invoice information |

### Operational APIs

| Method | Endpoint | Responsibility |
|---|---|---|
| GET | /api/v1/operations/dead-letters/{flow} | Inspect dead-letter messages |
| POST | /api/v1/operations/dead-letters/{flow}/replay | Replay authorized failed messages |
| GET | /actuator/health/liveness | Application liveness |
| GET | /actuator/health/readiness | Application readiness |

Internal service and operational APIs are not exposed as public
business routes through Kong.

### Example Order Request

```json
{
  "customerId": "CUST-001",
  "items": [
    {
      "productId": "PROD-001",
      "quantity": 2
    }
  ]
}
```

Order submission requires an authorized bearer token and an
idempotency key.

The platform obtains authoritative pricing from the Inventory service
rather than trusting client-supplied transaction prices.

See the [API contracts](docs/api-contracts.md) for detailed request
and response definitions.

---

## Database Architecture

PostgreSQL provides persistent storage for business applications.

Each business service uses an independent logical database.

| Database | Owner |
|---|---|
| cb_crm | CRM service |
| cb_inventory | Inventory service |
| cb_billing | Billing service |
| cb_middleware | Middleware service |
| cb_identity | Keycloak |

The identity database operates in a separate PostgreSQL deployment.

### Database Design Principles

- Independent application database ownership.
- Separate runtime and migration credentials.
- Least-privilege database access.
- No cross-service database grants.
- Flyway-managed schema migrations.
- Transactional consistency within each service.
- Unique constraints for duplicate prevention.
- Persistent order and invoice records.
- Transactional outbox storage.
- Processed-message tracking.
- Audit event persistence.

Cross-service communication occurs through APIs and messaging rather
than direct access to another application's database.

See the [data models](docs/data-models.md).

---

## Messaging Architecture

RabbitMQ provides asynchronous communication between Middleware
and Billing.

```mermaid
flowchart LR
    MW["Middleware"]
    MO[("Middleware Outbox")]
    MQ["RabbitMQ"]
    BILL["Billing"]
    BO[("Billing Outbox")]
    RETRY["Retry Queues"]
    DLQ["Dead Letter Queues"]
    OP["Authorized Replay Operator"]

    MW --> MO
    MO -->|"BillingRequested"| MQ
    MQ --> BILL
    BILL --> BO
    BO -->|"BillingCompleted or BillingFailed"| MQ
    MQ --> MW

    MQ --> RETRY
    RETRY --> MQ
    RETRY --> DLQ
    OP -->|"Controlled Replay"| DLQ
    DLQ -.->|"Republish Original Event"| MQ
```

### Messaging Reliability Controls

- Durable message exchanges.
- Ten durable quorum queues.
- Publisher confirmation.
- Message routability verification.
- Transactional outbox publishing.
- Consumer acknowledgements after successful persistence.
- Consumer deduplication.
- Bounded retry behavior.
- Dead-letter message isolation.
- Controlled and authorized replay.
- Persistent audit records.

The messaging architecture uses at-least-once delivery with
idempotent business processing.

It does not claim exactly-once message delivery.

---

## Security Architecture

Security is implemented across the application, identity, gateway,
database and infrastructure layers.

### Authentication

- OAuth 2.0 authorization code flow.
- PKCE for interactive authentication.
- Client credentials for machine-to-machine communication.
- RSA-signed JWT access tokens.
- Exact issuer validation.
- Service-specific audience validation.
- Token expiration validation.
- Independent internal JWKS access.

### Authorization

- Role-based access control.
- Permission-based API authorization.
- Separate machine identities.
- Order ownership enforcement.
- Restricted invoice access.
- Authorized operational message replay.
- Deny-by-default application security.

### API Gateway Security

| Control | Configuration |
|---|---|
| Gateway | Kong OSS |
| Deployment Mode | DB-less |
| Business Routes | Explicit allowlist |
| Order Submission Limit | 20 requests per minute |
| Order Retrieval Limit | 120 requests per minute |
| Maximum Request Size | 64 KiB |
| Connection Timeout | 1 second |
| Read and Write Timeout | 5 seconds |
| Gateway Retries | Disabled |
| Administrative Interface | Disabled |
| External Access | Local loopback port forwarding |

Rate limiting uses local gateway counters and the observed client
network identity.

### Container Security

- Non-root application execution.
- Read-only root filesystems where configured.
- Dropped Linux capabilities.
- Restricted privilege escalation.
- Resource limits.
- Locked container image identities.
- Restricted administrative interfaces.
- Namespace-scoped credentials.

### Network Security

Kubernetes NetworkPolicies restrict communication between application
components.

Validation demonstrated:

- Fourteen permitted network paths.
- Five denied network paths.
- Successful authorized service communication.
- Rejection of unauthorized network connections.

### Secret Management

Sensitive runtime configuration is generated locally and excluded
from version control.

The repository must not contain:

- Database passwords.
- Access tokens.
- Client secrets.
- Private signing keys.
- Generated Kubernetes Secret contents.
- Private kubeconfig files.
- Terraform state containing sensitive information.
- Private runtime configuration.

### Vulnerability Management

Trivy assessments cover the eight original and three observability Linux amd64
image locks, OS and recognized embedded libraries, image and source secrets, Maven POMs,
packaged JARs, recorded test-classpath dependencies and infrastructure
configuration. Native Compose, Ansible and Terraform checks supplement
the scanner. Source evidence includes file checksums, positive controls
for Markdown and byte-for-byte coverage of tracked symlink targets.

The automated local release gate checks image identity, scanner results,
the observability Helm render, source checksums and a maximum data age of 48 hours for the vulnerability
database and 96 hours for the Java index. Critical vulnerabilities and
detected secrets block release. High vulnerabilities and High or Critical
configuration findings require the policy's exact approved scope.
Approved observability dispositions also require live control evidence
that matches the scanned Alloy report and observability Helm render.
[Gate implementation](security/trivy/gate.py) · [Security policy](security/trivy/policy.json)

Using the same December 5 intelligence, the image hardening removed 88
package/advisory rows, reducing the count from 539 to 451. The December 8
released-lock assessment reported 508 rows after the intelligence refresh,
including two approved Keycloak High findings and six scanner-listed fixes.
The Guava finding remains an accepted residual risk for local development.
The other Keycloak High has a verified vendor CA backport. Three exact
ConfigMap findings have approved false-positive dispositions. All five
exceptions are reviewed on December 12 and expire December 19, 2026 at
00:00 UTC. [Phase 12 verification](docs/phase-12-verification.md)

The chart lock and provenance index record the approved Docker digest,
platform manifest, runtime config identity and local Kind alias.
Replicating the exact deployment requires the retained OCI artifacts.
Fresh-checkout reconstruction remains untested.
[Image lock](deployment/helm/connectbridge/files/images.json) · [Image provenance](deployment/helm/image-provenance.json)

---

## Reliability Engineering

ConnectBridge implements reliability mechanisms designed to preserve
business transaction integrity during controlled infrastructure and
application failures.

### Implemented Reliability Mechanisms

- Application liveness and readiness probes.
- Bounded dependency retries.
- Dependency timeout handling.
- Transactional outbox processing.
- Idempotent order submission.
- Consumer deduplication.
- Duplicate invoice prevention.
- Persistent transaction storage.
- Dead-letter queue isolation.
- Authorized message replay.
- Structured logging.
- Correlation identifier propagation.
- Graceful application shutdown.
- Persistent audit records.

### Validated Failure Scenarios

The development process has included controlled testing of:

- CRM service unavailability.
- Inventory dependency failures.
- PostgreSQL unavailability.
- RabbitMQ unavailability.
- Broker restart and recovery.
- Duplicate order submissions.
- Duplicate billing event delivery.
- Transaction rollback.
- Billing failure and retry exhaustion.
- Dead-letter message replay.
- Keycloak token acquisition failures.
- Invalid and unauthorized access tokens.
- Gateway upstream failures.
- Gateway timeout handling.
- Application workload replacement.
- Helm upgrade and rollback with persistent data verification.
- Kubernetes network isolation.

### Remaining Reliability Validation

- Comprehensive cross-component failure testing.
- Sustained workload and performance testing.
- Backup and restore exercises.
- Recovery objective measurement.
- Final user acceptance testing.

See the [reliability conventions](docs/reliability-conventions.md).

---

## Validation Results

The following results represent recorded development checkpoints,
rather than continuous production monitoring.

| Validation Area | Recorded Result |
|---|---|
| Kubernetes Infrastructure Acceptance Tests | 39/39 passed |
| Java 21 Regression Tests at Phase 12 | 93 passed, 0 failures, 0 errors, 0 skipped |
| Security Gate Tests | 26 passed, including 18 synthetic integration cases |
| ConnectBridge Kubernetes Workloads | 9/9 healthy |
| Kubernetes System Pods | 9/9 healthy |
| Helm Releases | 5 deployed |
| Persistent Volume Bindings | 4 preserved and bound |
| Locked Container Images | 8 verified |
| Permitted Network Paths | 14 passed |
| Denied Network Paths | 5 passed |
| Completed Orders at Phase 12 Checkpoint | 8 |
| Persisted Invoices | 1 per completed order |
| Authenticated End-to-End Workflow | Passed |
| Controlled Middleware Outage Recovery | Passed |
| Helm Upgrade and Rollback | Passed |

### Business Transaction Integrity

All six original orders and invoices remained intact. The two verification
orders reached `COMPLETED` with one invoice each. Both outbox events per
order were published, with a single persisted deduplication row for each
corresponding consumer and the original correlation ID.
[Phase 12 runtime evidence](docs/phase-12-verification.md#promotion-and-runtime-regression)

### Security Validation

Implemented security testing has covered:

- Missing access tokens.
- Malformed access tokens.
- Tampered token signatures.
- Expired access tokens.
- Incorrect token audiences.
- Insufficient permissions.
- Unauthorized order retrieval.
- Forged identity headers.
- Request size enforcement.
- API rate limiting.
- Unauthorized network communication.

Detailed results and residual findings are maintained in the phase
verification documentation.

---

## Resource Efficiency

ConnectBridge is designed to operate within a resource-constrained
local development environment.

### Recorded Development Environment

| Resource | Configuration |
|---|---|
| Workstation | Lenovo ThinkPad T480 |
| Processor | Intel Core i7-8550U |
| Logical CPUs | 8 |
| Installed Memory | 16 GB |
| Storage | Local NVMe SSD |
| Deployment Environment | Ubuntu Linux |
| Public Cloud Dependency | None |

### Recorded Kubernetes Memory Consumption

| Component | Observed Memory |
|---|---:|
| Keycloak | 604.2 MB |
| Kubernetes API Server | 300.2 MB |
| Middleware | 271.2 MB |
| Billing | 252.4 MB |
| Inventory | 231.0 MB |
| CRM | 228.7 MB |
| RabbitMQ | 181.0 MB |
| Kong | 101.2 MB |
| Application PostgreSQL | 90.52 MB |
| Identity PostgreSQL | 46.55 MB |

The complete Kind control-plane container was observed using
approximately 2.6 GiB of memory during a development snapshot.

These figures are point-in-time measurements, not sustained
performance benchmarks or production sizing guarantees.

Resource utilization will be evaluated further during the remaining
observability and integration testing phases.

---

## Project Structure

```text
connectbridge/
├── .github/
│   └── workflows/
├── infrastructure/
│   ├── terraform/
│   ├── ansible/
│   └── kind/
├── services/
│   ├── middleware/
│   ├── crm/
│   ├── inventory/
│   ├── billing/
│   ├── http-support/
│   └── messaging-support/
├── gateway/
│   └── kong/
├── identity/
│   └── keycloak/
├── messaging/
│   └── rabbitmq/
├── database/
│   └── postgresql/
├── observability/
│   ├── alloy/
│   ├── loki/
│   └── grafana/
├── deployment/
│   ├── docker/
│   └── helm/
├── security/
│   └── trivy/
├── tests/
│   ├── integration/
│   ├── security/
│   ├── reliability/
│   └── uat/
├── docs/
├── AGENTS.md
├── .gitignore
├── LICENSE
└── README.md
```

The structure includes directories reserved for upcoming
implementation phases.

Generated runtime data, credentials, local logs and build artifacts
are excluded from version control.

---

## Development Environment

The following tool versions represent the verified local
development baseline.

| Component | Version |
|---|---|
| Operating System | Ubuntu 26.04 LTS |
| Docker Engine | 29.10.1 |
| Docker Compose | 5.8.0 |
| Docker Buildx | 0.39.1 |
| Terraform | 1.17.2 |
| Ansible Core | 2.20.1 |
| kubectl | 1.37.3 |
| Kubernetes | 1.37.0 |
| Kind | 0.33.0 |
| Helm | 4.3.2 |
| Trivy | 0.76.2 |
| OpenJDK | 21.0.13.1 |
| Maven | 3.9.12 |
| Spring Boot | 4.1.3 |
| Apache Camel | 4.22.3 |
| PostgreSQL | 18 |
| RabbitMQ | 4.4.1 |
| Keycloak | 26.8.2 |
| Kong OSS | 3.9.5 |

Application dependencies and container image references are pinned
where appropriate to improve deployment reproducibility.

---

## Getting Started

### Prerequisites

The local development environment requires:

- Linux operating system.
- Git.
- Docker Engine and Docker Compose.
- Java 21.
- Maven.
- Terraform.
- Ansible.
- kubectl.
- Kind.
- Helm.
- Python 3.
- Trivy.

A workstation with at least four logical CPUs, 8 GB of RAM and
sufficient available disk space is the minimum environment baseline.
Additional memory is recommended for running the complete platform
alongside development applications.

### Clone the Repository

```bash
git clone https://github.com/komolafetemitope14/connectbridge.git

cd connectbridge
```

### Review the Environment

```bash
docker version
docker compose version
java -version
mvn -version
terraform version
ansible --version
kubectl version --client
kind version
helm version
trivy --version
```

Java 21 must be selected when building the application modules.

### Infrastructure Setup

Follow the infrastructure documentation in this order:

1. [Environment baseline](docs/environment-baseline.md)
2. [Terraform infrastructure](infrastructure/terraform/README.md)
3. [Ansible configuration](infrastructure/ansible/README.md)
4. [Kind Kubernetes infrastructure](infrastructure/kind/README.md)

### Application Deployment

Docker Compose configurations are maintained under:

```text
deployment/docker/
```

Helm charts and Kubernetes verification tools are maintained under:

```text
deployment/helm/
```

Follow the relevant phase verification documents for the required
bootstrap configuration, image preparation, credential provisioning
and deployment sequence.

Generated credentials and private runtime files are intentionally
not included in the repository.

Some locked images are locally built artifacts and may require
additional preparation on a fresh workstation.

A consolidated fresh-install procedure will be finalized during
the final documentation phase.

### Kubernetes Status Verification

After completing the documented cluster setup:

```bash
KCFG="$PWD/data/runtime/config/kubeconfig.yaml"

kubectl --kubeconfig "$KCFG" \
  --context kind-connectbridge get nodes

kubectl --kubeconfig "$KCFG" \
  --context kind-connectbridge get pods -A

kubectl --kubeconfig "$KCFG" \
  --context kind-connectbridge get pvc -A

helm --kubeconfig "$KCFG" \
  --kube-context kind-connectbridge list -A
```

### Container Image Verification

After preparing the required local container images:

```bash
python3 deployment/helm/load-images.py --check
```

### Kubernetes Deployment Verification

After completing the documented application deployment:

```bash
python3 deployment/helm/verify-deployed.py
```

### Local Business API Access

| Component | Local Endpoint |
|---|---|
| Kong API Gateway | http://127.0.0.1:8088 |
| Keycloak | http://127.0.0.1:8090 |

These endpoints require the corresponding local port-forwarding
sessions or documented Docker Compose deployment.

---

## Implementation Roadmap

### Overall Progress

**77.78% locally accepted** (14 of 18 phases) and **72.22% published**
(13 of 18 phases through Phase 12). These counts weight each roadmap
phase equally.

| Phase | Implementation | Status |
|---|---|---|
| 0 | Environment Cleanup and Preparation | Completed |
| 1 | Development Tool Installation | Completed |
| 2 | Repository and Architecture Documentation | Completed |
| 3 | Terraform Infrastructure Provisioning | Completed |
| 4 | Ansible Configuration Automation | Completed |
| 5 | Local Kubernetes Infrastructure | Completed |
| 6 | Spring Boot Microservices | Completed |
| 7 | Apache Camel Middleware | Completed |
| 8 | RabbitMQ Messaging Integration | Completed |
| 9 | Keycloak Authentication and Authorization | Completed |
| 10 | Kong API Gateway Integration | Completed |
| 11 | Helm Application Deployment | Completed |
| 12 | Consolidated Trivy Security Scanning | Completed |
| 13 | Logging, metrics and native Prometheus alerting | Owner accepted locally, publication pending |
| 14 | GitHub Actions CI Pipeline | Pending |
| 15 | Integration, Security and Reliability Testing | Pending |
| 16 | User Acceptance Testing | Pending |
| 17 | Final Documentation and Release | Pending |

### Implementation Checklist

- [x] Local infrastructure preparation
- [x] GitHub repository initialization
- [x] Infrastructure tool installation
- [x] Project directory structure
- [x] Git exclusion configuration
- [x] Functional and non-functional requirements
- [x] Architecture documentation
- [x] Terraform infrastructure provisioning
- [x] Ansible configuration automation
- [x] Local Kubernetes cluster deployment
- [x] Spring Boot application development
- [x] PostgreSQL database integration
- [x] Apache Camel middleware implementation
- [x] RabbitMQ messaging integration
- [x] Transactional outbox implementation
- [x] Idempotent transaction processing
- [x] Keycloak authentication and authorization
- [x] Kong API Gateway integration
- [x] Kubernetes application deployment
- [x] Kubernetes NetworkPolicy validation
- [x] Persistent volume validation
- [x] Helm upgrade and rollback verification
- [x] Consolidated Trivy security scanning
- [x] Grafana Alloy and Loki integration for centralized application logs
- [x] Private Prometheus metrics and native alert evaluation
- [x] Controlled alert detection and recovery
- [ ] Grafana operational dashboards
- [ ] GitHub Actions CI pipeline
- [ ] Comprehensive integration and security testing
- [ ] Final reliability and failure recovery testing
- [ ] Backup and restore validation
- [ ] User acceptance testing
- [ ] Final documentation and release

### Latest Completed Milestone

Phase 13 Assignment A passed its local rollout and security acceptance.
Eight patched images resolved CVE-2026-136270. Grafana 13.4.0 and Alloy
1.22.0 serve the verified correlation-ID dashboard and log pipeline. The
released security gate passed, and all seven persistent volume pairs and
the original business records were preserved. Assignment B adds a private
Prometheus release and two PostgreSQL exporters. All ten scrape targets
passed locally, and Prometheus retained historical data across a restart.
The owner accepted Assignment B under the Loki-only Grafana scope.
The owner accepted Assignment C and closed Phase 13 under the agreed
simplified scope. Prometheus evaluates nine local alerts.
A controlled exporter outage produced a pending alert, a firing alert
and a verified resolution. Prometheus retains data for up to 48 hours
or 1 GiB on a 2 GiB claim. Grafana remains Loki-only. External notification
delivery and Grafana metrics dashboards are outside the authorized scope.
The exact local image locks require access to the verified OCI artifacts.
Installation, image reconstruction, and evidence locations are documented
separately. [Observability operations](observability/README.md)

[Phase 13 verification](docs/phase-13-verification.md) ·
[Alert runbooks](docs/observability-runbooks.md)

Phase 12 completed the local security inventory, image remediation,
provenance verification, policy tests and released-lock assessment.
The repository owner approved the local release. Phase 13 covers Grafana,
Alloy and Loki observability. [Phase 12 verification](docs/phase-12-verification.md)

Phase 11 completed the Helm deployment and rollback milestones:

- Helm chart implementation.
- Locked container image preparation.
- Kubernetes Secret provisioning.
- Database deployment.
- Identity management deployment.
- Messaging infrastructure deployment.
- Business application deployment.
- API Gateway deployment.
- Network security validation.
- Authenticated business workflow validation.
- Controlled Helm upgrade and rollback with persistence verification.
- Final runtime, Java, configuration and source-secret regression.

---

## Documentation

### Architecture and Requirements

| Document | Description |
|---|---|
| [System Architecture](docs/architecture.md) | Overall platform architecture |
| [Environment Baseline](docs/environment-baseline.md) | Local infrastructure requirements |
| [Functional Requirements](docs/functional-requirements.md) | Business and application requirements |
| [Non-Functional Requirements](docs/non-functional-requirements.md) | Security, reliability and performance objectives |
| [Application Architecture](docs/application-architecture.md) | Application component design |
| [API Contracts](docs/api-contracts.md) | API request and response specifications |
| [Data Models](docs/data-models.md) | Database and event data structures |
| [Reliability Conventions](docs/reliability-conventions.md) | Reliability and operational engineering standards |

### Infrastructure Documentation

| Document | Description |
|---|---|
| [Terraform](infrastructure/terraform/README.md) | Infrastructure provisioning |
| [Ansible](infrastructure/ansible/README.md) | Configuration management |
| [Kind](infrastructure/kind/README.md) | Kubernetes infrastructure |
| [Kubernetes Acceptance Tests](infrastructure/kind/tests/README.md) | Infrastructure validation |

### Implementation Verification

| Document | Description |
|---|---|
| [Phase 9 Verification](docs/phase-9-verification.md) | Identity management and authorization |
| [Phase 10 Verification](docs/phase-10-verification.md) | API Gateway implementation |
| [Phase 11 Verification](docs/phase-11-verification.md) | Helm and Kubernetes application deployment |
| [Phase 12 Verification](docs/phase-12-verification.md) | Security scanning, image promotion and local release gate |
| [Phase 13 Verification](docs/phase-13-verification.md) | Local observability infrastructure and log verification |

Additional documentation and verification records are maintained
throughout the repository.

---

## Current Limitations

ConnectBridge is an active engineering and learning project.

The current implementation has the following limitations:

- Deployment operates on a single-node local Kubernetes cluster.
- High availability across multiple nodes has not been implemented.
- RabbitMQ quorum queues operate within a single-node environment.
- Public cloud deployment is outside the current project scope.
- Local HTTP and messaging communication are not equivalent to
  production-grade encrypted service communication.
- Production certificate lifecycle management is not implemented.
- Gateway rate limiting uses local counters.
- Inventory validation does not implement distributed stock
  reservation.
- Messaging provides at-least-once delivery rather than exactly-once
  delivery.
- Container vulnerabilities remain, including the time-limited Keycloak
  Guava exception. Trivy coverage depends on recognized packages and rule
  support. Native Compose and Ansible checks supplement limited scanner
  detection for these formats.
- Exact local image locks require retained OCI content. Fresh-checkout
  reconstruction and portable signed provenance remain open.
- A maintained and compatible Kong OSS replacement remains unverified.
- Persistent volumes use a Delete reclaim policy and must be
  handled carefully.
- Persistent volume retention during release uninstall has not
  been established.
- Centralized application logs use the local single-node store.
  Prometheus collects private metrics and evaluates alerts locally.
  Grafana's Prometheus datasource, metrics dashboards and external alert
  delivery remain deferred.
- Continuous integration automation remains planned.
- Sustained performance benchmarks remain incomplete.
- Backup and disaster recovery objectives have not been fully
  validated.
- Final user acceptance testing remains pending.

The platform is not presented as a production-certified,
highly available enterprise deployment.

---

## Engineering Focus

ConnectBridge demonstrates practical engineering capabilities
across multiple infrastructure and software disciplines.

### Forward Deployed Engineering

- Enterprise application integration.
- Business workflow implementation.
- API interoperability.
- Authentication and authorization.
- Deployment configuration.
- Technical troubleshooting.
- Translating business requirements into working systems.

### DevOps Engineering

- Infrastructure as Code.
- Configuration management.
- Containerization.
- Kubernetes orchestration.
- Helm deployment management.
- Environment reproducibility.
- Dependency and image management.
- Planned continuous integration automation.

### Site Reliability Engineering

- Failure isolation.
- Controlled recovery testing.
- Application health monitoring.
- Idempotent transaction processing.
- Dependency timeout management.
- Persistent storage validation.
- Resource utilization analysis.
- Operational documentation.
- Centralized application logging and correlation searches.

### Platform Engineering

- Shared application support libraries.
- Standardized deployment configurations.
- Namespace isolation.
- Service identity management.
- API traffic governance.
- Reusable infrastructure components.
- Security and reliability conventions.

### AI Infrastructure Engineering Foundations

Although ConnectBridge does not currently implement AI model
serving or machine learning workloads, its infrastructure provides
transferable engineering foundations for:

- Containerized service deployment.
- Resource-constrained workload management.
- Distributed application communication.
- API-based service integration.
- Infrastructure automation.
- Secure workload isolation.
- Operational reliability.
- Future observability and deployment automation.

---

## Project Scope

ConnectBridge is a hands-on enterprise integration, infrastructure
automation and reliability engineering project.

The CRM, Inventory and Billing services represent simulated
enterprise applications.

All business transactions use development and test data.

The project is intended for:

- Technical learning.
- Enterprise integration experimentation.
- Infrastructure engineering practice.
- Security validation.
- Reliability engineering.
- Professional portfolio demonstration.

It is not intended for production processing of real customer
information or financial transactions.

---

## Author

**Temitope Komolafe**

IT Infrastructure and Support Engineer | Systems Administration |
DevOps | Site Reliability Engineering | Enterprise Integration

- GitHub: https://github.com/komolafetemitope14
- Portfolio: https://komolafetemitope14.github.io/portfolio/
- Repository: https://github.com/komolafetemitope14/connectbridge

---

## License

See the [LICENSE](LICENSE) file for licensing information.

---

**ConnectBridge — Secure Integration. Reliable Transactions.
Reproducible Infrastructure.**
