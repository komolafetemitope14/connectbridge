# ConnectBridge - Application Architecture

## 1. Purpose

This document defines the application-level architecture
for the ConnectBridge enterprise middleware platform.

It supplements the existing system architecture and
functional and non-functional requirements.

Status: Proposed implementation design.

## 2. Related Documentation

- [System Architecture](architecture.md)
- [Functional Requirements](functional-requirements.md)
- [Non-Functional Requirements](non-functional-requirements.md)
- [Environment Baseline](environment-baseline.md)

## 3. Application Technology

| Component | Technology |
|---|---|
| Programming language | Java 21 |
| Application framework | Spring Boot |
| Build management | Apache Maven |
| Integration framework | Apache Camel |
| Persistence | PostgreSQL |
| Messaging | RabbitMQ |
| Authentication | Keycloak |
| API gateway | Kong |
| Container runtime | Docker |
| Orchestration | Kubernetes |

Application dependency versions shall be selected,
verified and pinned during implementation.

## 4. Maven Project Architecture

The application shall use a Maven multi-module project.

The parent POM shall be located at services/pom.xml.

The parent project shall centralize Java configuration,
dependency management and build conventions.

The four application modules shall be:

- crm
- inventory
- billing
- middleware

Each module shall produce an independently deployable
Spring Boot application artifact.

The `http-support` library is packaged inside each executable JAR.
It provides the common servlet filter, Problem Details handling
and UTC log customization, including controlled domain and dependency
errors. Each application uses Spring JDBC and Flyway for its own database.

Business services shall not depend directly on the
implementation modules of other business services.

Services shall communicate through defined API
contracts and messaging interfaces.

## 5. Service Responsibilities

### CRM Service

- Own simulated customer records.
- Retrieve customer information.
- Validate customer existence and eligibility.
- Expose structured API responses.

### Inventory Service

- Own simulated product and stock records.
- Retrieve product information.
- Validate requested product quantities.
- Report product availability.

Availability validation does not guarantee stock
reservation or inventory allocation.

### Billing Service

- Own invoice records.
- Process validated billing requests.
- Prevent duplicate invoice creation.
- Publish billing outcomes during messaging integration.

### Middleware Service

- Validate incoming order requests.
- Coordinate CRM and Inventory interactions.
- Transform external payloads into canonical models.
- Manage order transaction state.
- Persist orders and pending outbox events.
- Coordinate asynchronous billing processing.
- Expose transaction status retrieval.

## 6. Local Development Ports

| Service | Port |
|---|---:|
| CRM | 8081 |
| Inventory | 8082 |
| Billing | 8083 |
| Middleware | 8084 |
| Kong gateway | 8088 |
| Grafana | 3001 |

Ports shall be checked before starting applications.

Direct application access during local development
shall bind to the loopback interface where practical.

Kubernetes service ports and host port-forwarding
assignments shall be configured separately.

## 7. Java Package Conventions

Base package:

    io.github.komolafetemitope14.connectbridge

Each service shall have its own package namespace.

Application packages may include:

- controller
- service
- repository
- entity
- dto
- exception
- config
- client

Packages shall be introduced according to actual
application responsibilities.

## 8. Application Layering

Controllers shall manage HTTP request and response
handling without embedding business logic.

Application services shall implement business rules
and coordinate application operations.

Repositories shall manage persistent data access.

Entities shall represent persistent domain records.

Data transfer objects shall define API request and
response contracts.

Database entities shall not be exposed directly
as external API responses.

External service clients shall use configurable
connection and response timeouts.

## 9. Database Ownership

The initial deployment shall use a dedicated
ConnectBridge PostgreSQL instance.

| Service | Logical Database | Application Account |
|---|---|---|
| CRM | cb_crm | cb_crm_app |
| Inventory | cb_inventory | cb_inventory_app |
| Billing | cb_billing | cb_billing_app |
| Middleware | cb_middleware | cb_middleware_app |

Each service shall own its logical database.

Database permissions shall restrict application
accounts to their required resources.

Schema migration privileges shall be separated
from runtime application privileges where practical.

Services shall not directly access or modify
another service's business records.

Database schema migrations shall be version-controlled.

Existing host databases shall remain unaffected.

## 10. Transaction Reliability

The middleware shall persist an accepted order and
its pending outbox event in one database transaction.

HTTP 202 Accepted shall only be returned after
successful durable transaction commitment.

Order acceptance does not indicate billing completion.

The billing implementation shall prevent duplicate
invoice creation using database uniqueness constraints
and idempotent processing.

RabbitMQ integration shall assume at-least-once delivery.

Billing results shall also use reliable publication
mechanisms to prevent lost transaction updates.

## 11. Application Configuration

Application settings shall be externalized.

Environment-specific configuration shall not require
modification of application source code.

Credentials shall not be embedded in source code,
container images or committed configuration files.

Local development shall use simulated business data.

Java 21 shall be selected for ConnectBridge builds
without changing the host's default Java 17 environment.

## 12. Operational Boundaries

Each service shall expose internal application
health and readiness endpoints.

Structured logs shall include correlation identifiers
where applicable.

Access tokens, credentials and sensitive payloads
shall not be recorded in application logs.

Application deployments shall be introduced
incrementally within available host resources.

Phase 6.4 verification and local run commands are recorded in
[Application foundation verification](phase-6.4-verification.md).

## 13. Implementation Scope

Phase 6 establishes the Spring Boot application
foundation, business services, persistence and tests.

Phase 7 integrates Apache Camel inside Middleware for synchronous
dependency routing, enrichment and canonical JSON/XML translation.
The durable order and outbox transaction remains in Spring JDBC.
See the [Phase 7 verification record](phase-7-verification.md).

Phase 8 connects the Billing and Middleware outboxes and consumers
to RabbitMQ through Spring AMQP. The transport reuses the existing
business transaction handlers and keeps Camel on synchronous order
enrichment. See the [Phase 8 verification record](phase-8-verification.md).

Keycloak, Kong and centralized observability follow in subsequent
phases.

Development-only interfaces shall not be represented
as production-ready authenticated APIs.

## 14. Design Limitations

This architecture describes the intended application
implementation and does not represent deployed services.

Production high availability, replicated databases,
stock reservation and distributed transaction
guarantees are outside the initial implementation scope.

API contracts, data models, transaction state
transitions and error conventions shall be documented
separately before their implementation.
