# ConnectBridge Error Handling and Reliability Conventions

## 1. Purpose

This document defines the proposed error handling,
failure recovery and operational reliability
conventions for ConnectBridge.

These conventions shall guide application development,
middleware integration, asynchronous messaging,
security enforcement and operational monitoring.

Related documentation:

- [Architecture](architecture.md)
- [Application Architecture](application-architecture.md)
- [API Contracts](api-contracts.md)
- [Data Models](data-models.md)
- [Functional Requirements](functional-requirements.md)
- [Non-Functional Requirements](non-functional-requirements.md)

This document describes design requirements rather
than verified runtime reliability guarantees.

## 2. Reliability Principles

ConnectBridge shall distinguish business failures
from temporary infrastructure failures.

Accepted transactions shall remain durable across
recoverable application and infrastructure failures.

Retry operations shall be bounded and shall not
introduce duplicate business effects.

Cross-service operations shall use explicit
timeouts and controlled failure handling.

Failures shall remain observable through structured
logs, correlation identifiers and operational metrics.

Sensitive information shall not be exposed through
error responses or operational diagnostics.

Recovery operations shall preserve transaction
integrity and require appropriate authorization.

Reliability guarantees shall require automated
testing and measured operational evidence.

## 3. Error Classification

Application failures shall use controlled
error classifications.

| Classification | Description | Retry Policy |
|---|---|---|
| VALIDATION | Invalid request structure or values | No |
| BUSINESS | Business rule rejection | No |
| AUTHENTICATION | Missing or invalid credentials | No |
| AUTHORIZATION | Insufficient permissions | No |
| CONFLICT | Conflicting request or transaction state | No |
| TRANSIENT_DEPENDENCY | Recoverable dependency failure | Conditional |
| PERMANENT_DEPENDENCY | Non-recoverable dependency failure | No |
| INTERNAL | Unexpected application failure | No by default |

Error classification shall determine the appropriate
response, recovery policy and operational action.

Retry eligibility shall require both a transient
failure and a safely repeatable operation.

An uncertain operation outcome shall require
idempotent recovery or reconciliation.

Temporary dependency failures shall not automatically
produce terminal business transaction failures.

Duplicate messages shall be handled through
idempotent processing rather than repeated
business changes.

## 4. Structured API Error Responses

Application error responses shall follow the
RFC 9457 Problem Details convention.

The response content type shall be
application/problem+json.

| Field | Purpose |
|---|---|
| type | Stable problem type identifier |
| title | Short human-readable error summary |
| status | Associated HTTP status code |
| detail | Safe description of the specific failure |
| instance | Associated request path |
| errorCode | Stable application error identifier |
| correlationId | Cross-service correlation identifier |
| errors | Optional field validation details |

The status field shall match the HTTP response status.

The errorCode field shall support programmatic
error classification by API consumers.

Clients shall not depend on human-readable
error descriptions for application decisions.

Error responses shall not expose stack traces,
SQL statements, credentials, access tokens,
internal hostnames or implementation details.

The X-Correlation-ID response header shall match
the correlationId field in the error response.

## 5. HTTP Status and Error Code Mapping

Application error codes shall use stable uppercase
identifiers separated by underscores.

| HTTP Status | Error Code | Classification |
|---|---|---|
| 400 | VALIDATION_ERROR | VALIDATION |
| 401 | AUTHENTICATION_REQUIRED | AUTHENTICATION |
| 403 | ACCESS_DENIED | AUTHORIZATION |
| 404 | RESOURCE_NOT_FOUND | BUSINESS |
| 409 | IDEMPOTENCY_CONFLICT | CONFLICT |
| 409 | STATE_CONFLICT | CONFLICT |
| 415 | UNSUPPORTED_MEDIA_TYPE | VALIDATION |
| 422 | CUSTOMER_INACTIVE | BUSINESS |
| 422 | INSUFFICIENT_INVENTORY | BUSINESS |
| 429 | RATE_LIMIT_EXCEEDED | TRANSIENT_DEPENDENCY |
| 500 | INTERNAL_ERROR | INTERNAL |
| 503 | DEPENDENCY_UNAVAILABLE | TRANSIENT_DEPENDENCY |
| 503 | DEPENDENCY_CONFIGURATION_ERROR | PERMANENT_DEPENDENCY |
| 504 | DEPENDENCY_TIMEOUT | TRANSIENT_DEPENDENCY |

The HTTP status shall describe the client-visible
outcome of the request.

The application error code shall provide a more
specific machine-readable failure reason.

Authentication failures shall include the applicable
WWW-Authenticate response header.

Rate limit responses should include Retry-After
when an appropriate retry interval is available.

HTTP status codes alone shall not determine
automatic retry eligibility.

## 6. Error Response Example

Example request validation failure:

    {
      "type": "urn:connectbridge:problem:validation",
      "title": "Request validation failed",
      "status": 400,
      "detail": "One or more request fields are invalid.",
      "instance": "/api/v1/orders",
      "errorCode": "VALIDATION_ERROR",
      "correlationId": "example-correlation-001",
      "errors": [
        {
          "field": "items[0].quantity",
          "message": "Quantity must be positive"
        }
      ]
    }

Field validation details shall identify invalid
fields without exposing sensitive submitted values.

Dependency error responses shall be translated into
controlled ConnectBridge error responses.

Raw downstream response bodies shall not be
forwarded directly to external API consumers.

An unavailable messaging broker shall not invalidate
an order that has already been durably accepted.

A failed order acceptance database transaction
shall not return HTTP 202.

Gateway-generated errors should follow the common
error convention where supported by gateway capabilities.

Asynchronous billing failures shall be represented
through controlled business events and persisted
transaction states rather than retroactive HTTP errors.

## 7. Correlation Identifier Conventions

HTTP requests shall use the X-Correlation-ID header.

A correlation identifier shall be generated using
a UUID when the incoming header is absent.

Incoming correlation identifiers shall contain
between 1 and 128 characters.

Allowed characters shall be ASCII letters, digits,
hyphens, underscores and periods.

Invalid correlation identifiers shall produce
HTTP 400 with a newly generated safe identifier.

Invalid supplied values shall not be reflected
in responses or application logs.

Supply a single header value. Repeated header lines, including
identical values, and comma-combined values are rejected as invalid.

The validated correlation identifier shall be
propagated through:

- HTTP requests.
- HTTP responses.
- Application logs.
- Asynchronous event envelopes.
- Associated audit records.

Asynchronous processing shall preserve the
correlation identifier of the originating request.

Correlation identifiers shall not be treated as
authentication credentials or authorization evidence.

Correlation identifiers shall not replace
transaction identifiers or idempotency keys.

## 8. Structured Logging Conventions

Application logs shall use structured JSON records.

Log timestamps shall use ISO 8601 UTC formatting.

| Field | Purpose |
|---|---|
| timestamp | Time of the recorded event |
| service | Originating application service |
| level | Log severity |
| message | Safe human-readable description |
| correlationId | Cross-service request identifier |
| transactionId | Business transaction identifier |
| eventId | Asynchronous event identifier |
| outcome | Operation result |
| errorCode | Controlled application error code |

Fields that are not applicable to an operation
may be omitted.

The supported log levels shall include:

- DEBUG
- INFO
- WARN
- ERROR

The default application log level shall be INFO.

DEBUG logging shall be enabled only when required
for controlled troubleshooting.

Request and message processing contexts shall
be cleared after processing completes.

Correlation context shall be explicitly propagated
across asynchronous execution boundaries.

Log messages shall use controlled descriptions
rather than unrestricted external input.

## 9. Sensitive Information Protection

Application logs shall not contain:

- Passwords.
- Access tokens.
- Refresh tokens.
- Authorization header values.
- Database credentials.
- Private cryptographic keys.
- Complete sensitive request payloads.
- Complete sensitive response payloads.

Sensitive information shall be excluded or
redacted before log records are emitted.

Untrusted input shall be sanitized to prevent
log injection and misleading log records.

Internal diagnostic information shall be restricted
to authorized operational personnel.

Grafana Alloy shall collect application logs
for centralized storage in Grafana Loki.

Loki labels shall use bounded-cardinality values
such as service, environment and log level.

Correlation identifiers, transaction identifiers,
event identifiers and customer identifiers shall
not be used as Loki labels.

Log access shall follow least privilege principles.

Log retention and deletion policies shall be
defined before production deployment.

Application logging and audit logging shall
not replace each other.

## 10. Dependency Timeout Conventions

External dependency operations shall use explicit
and configurable timeout values.

The timeout policy shall distinguish between:

- Connection timeout.
- Response timeout.
- Overall operation deadline.

Dependency operations shall not wait indefinitely.

The overall operation deadline shall include
connection time, response time, processing time
and retry delays.

Downstream operations shall respect the remaining
request deadline.

Retries shall not begin when insufficient time
remains to complete another attempt safely.

Dependency timeouts shall produce controlled
application errors and operational log records.

Timeouts shall not automatically imply that
a remote operation failed to complete.

Initial timeout values shall be configurable
and validated through integration testing.

Timeout tuning shall consider the documented
application performance objectives.

## 11. Retry Eligibility and Limits

Automatic retries shall be restricted to
recoverable transient failures.

A retry shall require both a recoverable failure
and an operation that is safe to repeat.

| Failure | Automatic Retry |
|---|---|
| Temporary connection failure | Conditional |
| Dependency timeout | Conditional |
| Temporary service unavailability | Conditional |
| Rate limit exceeded | Conditional |
| Request validation failure | No |
| Authentication failure | No |
| Authorization failure | No |
| Business rule rejection | No |
| Permanent configuration failure | No |
| Unexpected internal error | No by default |

A retry sequence shall permit a maximum of
three retries after the initial attempt.

The maximum number of attempts shall be four.

The retry limit shall be configurable within
the documented reliability constraints.

Retry attempts shall stop when the operation
deadline is exhausted.

Operations with uncertain outcomes shall require
idempotent recovery or reconciliation.

Retries shall not create duplicate orders,
invoices or other business side effects.

Retry ownership shall be explicit to prevent
multiplicative retries across application layers.

## 12. Retry Backoff and Failure Recovery

Retry delays shall use bounded exponential
backoff with randomized jitter.

The initial delay, maximum delay and retry
limit shall be configurable.

Retry-After instructions shall be respected
when applicable and within the operation deadline.

Immediate uncontrolled retry loops are prohibited.

Retry attempts shall record the correlation
identifier, attempt number and controlled outcome.

Exhausted synchronous retries shall produce
an appropriate controlled API error.

Exhausted asynchronous retries shall follow
the messaging recovery policy.

Durably accepted transactions shall not be
discarded when temporary retry limits are reached.

Infrastructure failures shall not automatically
produce terminal business failure states.

Repeated dependency failures shall be observable
through operational logs and metrics.

Retry policies shall be validated using controlled
dependency failure and recovery scenarios.

## 13. Reliable Event Publication

ConnectBridge shall use the transactional outbox
pattern for reliable business event publication.

Business state changes and associated outbox
records shall be committed atomically.

Pending outbox records shall remain recoverable
across application and broker restarts.

RabbitMQ publisher confirmations shall be used
to verify broker acceptance.

Unroutable messages shall be detected.

An outbox record shall be marked as published
only after successful broker confirmation
and verification that the message was routable.

Unconfirmed publications shall remain recoverable.

Publication retries shall preserve the original
event identifier and correlation identifier.

Publication retry sequences shall be bounded.

After a retry sequence is exhausted, the event
shall remain pending for controlled recovery.

Repeated publication failures shall trigger
operational alerts and delayed recovery attempts.

Unpublished business events shall not be
silently discarded.

Durable messaging configuration shall be used
for business-critical events.

## 14. Consumer Acknowledgement and Deduplication

Business event delivery shall follow an
at-least-once delivery model.

Consumers shall assume that duplicate message
delivery is possible.

Message processing shall validate the event
envelope, event type and schema version.

Consumers shall use the event identifier
for message deduplication.

Deduplication records and associated business
state changes shall be committed atomically.

Billing shall enforce invoice uniqueness
for each order identifier.

Consumer acknowledgement shall occur only
after successful database commitment or
confirmation of a previously processed event.

Failed processing transactions shall be
rolled back before retry or recovery.

Transient processing failures may be retried
according to the bounded retry policy.

Invalid or permanently unprocessable messages
shall follow the dead-letter recovery policy.

Conflicting terminal business results shall
be investigated through reconciliation.

Exactly-once message delivery is not assumed.

## 15. Dead-Letter Queues and Controlled Replay

Messages that exhaust their processing retries
shall be routed to a dead-letter queue.

Permanent processing failures shall not
enter uncontrolled retry loops.

Dead-letter routing shall be configured and
validated to prevent silent message loss.

Dead-letter messages shall retain their original
event identifiers and correlation identifiers
where those identifiers are available.

Failure metadata shall use controlled error
codes and safe diagnostic descriptions.

Dead-letter queue growth shall be monitored.

A dead-letter message shall not automatically
indicate a terminal business transaction failure.

Accepted orders awaiting confirmed billing
results shall remain recoverable.

Middleware authenticates all replay requests with the Orders audience and
requires `messaging-replay`. Inspection uses a separate permission. Middleware
holds the broker credential and records the verified issuer and subject as the
audit actor. Replay keeps the original delivery when confirmation is uncertain
or the destination is unroutable.

The underlying failure shall be investigated
before replay is initiated.

Replay shall preserve the original event
identifier for duplicate detection.

Replay publication shall be confirmed before
the original dead-letter message is removed.

Replay operations shall generate audit records.

Audit records shall identify the authorized
actor, event, reason, timestamp and outcome.

Messages requiring business data correction
shall follow an authorized reconciliation process.

Dead-letter messages shall not be silently
purged or modified to bypass validation.

## 16. Application Health Checks

Spring Boot Actuator shall provide application
health endpoints.

The supported health endpoints shall include:

- /actuator/health
- /actuator/health/liveness
- /actuator/health/readiness

Liveness checks shall determine whether the
application remains operational.

Liveness checks shall not depend on external
database, messaging or HTTP service availability.

Readiness checks shall determine whether the
application can safely receive traffic.

Readiness shall reflect essential dependencies
and the supported operating mode of each service.

CRM and Inventory readiness shall consider
their respective database availability.

Billing readiness shall consider its database
and supported message processing capabilities.

Middleware readiness shall consider its database
and ability to accept requests safely.

A temporary broker outage shall not automatically
invalidate durable order acceptance.

Dependency failures shall produce controlled
errors when individual operations cannot proceed.

Kubernetes startup probes shall be configured
where required for application initialization.

Health responses shall not expose sensitive
internal diagnostic information.

Probe thresholds and intervals shall be validated
during deployment and reliability testing.

## 17. Operational Metrics

Application metrics shall support operational
monitoring and reliability investigation.

| Metric Category | Measurement |
|---|---|
| Request traffic | HTTP request count and rate |
| Request latency | HTTP response duration |
| Error rate | Failed request proportion |
| Dependency failures | Failed dependency operations |
| Retry activity | Retry attempts and exhaustion |
| Order processing | Accepted and completed orders |
| Pending transactions | Orders awaiting billing results |
| Outbox backlog | Pending event publication count |
| Publication failures | Failed event publications |
| Queue depth | Messages awaiting processing |
| Dead-letter backlog | Messages awaiting recovery |
| Duplicate delivery | Duplicate messages detected |
| Resource utilization | CPU and memory consumption |

Metrics shall use bounded-cardinality dimensions.

Correlation identifiers, customer identifiers,
order identifiers and event identifiers shall
not be used as metric labels.

Operational dashboards shall distinguish
business failures from infrastructure failures.

Monitoring shall identify growing backlogs,
repeated failures and abnormal request latency.

Performance measurements shall be evaluated
against documented non-functional requirements.

Alert thresholds shall be established using
observed baseline behavior and reliability tests.

Metrics and diagnostic endpoints shall be
restricted to authorized operational access.

## 18. Reliability and Failure Testing

Reliability testing shall use controlled failure
scenarios in the local development environment.

| Test ID | Failure Scenario | Expected Behavior |
|---|---|---|
| REL-001 | Invalid correlation identifier | Controlled HTTP 400 |
| REL-002 | Missing correlation identifier | Safe identifier generated |
| REL-003 | CRM service unavailable | Controlled dependency error |
| REL-004 | Inventory response timeout | Bounded retry or controlled error |
| REL-005 | Order database unavailable | No successful order acceptance |
| REL-006 | RabbitMQ unavailable | Accepted outbox events retained |
| REL-007 | Unroutable event publication | Outbox remains recoverable |
| REL-008 | Duplicate billing event | No duplicate invoice |
| REL-009 | Billing database transaction failure | Processing rolled back |
| REL-010 | Consumer crash after database commit | Safe duplicate handling |
| REL-011 | Message retry exhaustion | Dead-letter recovery |
| REL-012 | Unauthorized replay attempt | Replay denied |
| REL-013 | Authorized message replay | Controlled and audited recovery |
| REL-014 | Conflicting terminal billing result | Reconciliation required |
| REL-015 | Temporary dependency outage | No unnecessary liveness restart |
| REL-016 | Application restart | Durable business state retained |
| REL-017 | Sensitive information in input | No sensitive log disclosure |
| REL-018 | Sustained request workload | Performance objectives evaluated |

Tests shall verify both externally visible
behavior and persisted business state.

Failure scenarios shall verify correlation
propagation and operational diagnostic evidence.

Recovery tests shall verify that accepted
transactions remain recoverable.

Tests shall verify that retries and duplicate
delivery do not produce duplicate business effects.

Failure injection shall be restricted to the
ConnectBridge development environment.

Test evidence shall record expected behavior,
actual behavior and the final result.

Documentation validation shall not be treated
as evidence of runtime reliability.

## 19. Reliability Design Limitations

This document defines proposed reliability
conventions for ConnectBridge.

Documentation validation does not establish
runtime reliability or production readiness.

The local single-node Kubernetes environment
does not provide infrastructure high availability.

Exactly-once message delivery is not guaranteed.

Distributed atomic transactions across independent
services are not assumed.

Durable message recovery depends on correctly
configured persistence and messaging infrastructure.

Timeout values, retry intervals, probe thresholds
and alert thresholds require implementation testing.

Performance and recovery objectives require
measured operational evidence.

Backup and restoration procedures require
independent recovery validation.

Production deployment would require additional
security, capacity and availability assessments.

Reliability claims shall be supported by
repeatable tests and documented evidence.

## 20. Cross-Service Reliability Clarifications

Each HTTP request shall have a validated
request correlation identifier.

An idempotent order replay shall preserve
the original acceptance representation.

The response header shall identify the current
request correlation identifier.

The stored acceptance response shall preserve
the original order correlation identifier.

Asynchronous business events shall preserve
the originating order correlation identifier.

Structured error responses shall use the current
request correlation identifier.

Dead-letter replay shall verify successful
broker confirmation and message routability
before removing the original dead-letter message.

An uncertain replay publication outcome shall
remain recoverable through duplicate detection.

Retry limits shall not be interpreted as
permission to discard durable business events.

## Phase 6 Operational Behavior

PostgreSQL participates in readiness. Liveness depends only on the
application lifecycle. Middleware can serve order lookups and committed
replays while CRM or Inventory is unavailable. A new order that needs
an unavailable dependency receives a controlled problem response.

Middleware applies configurable connect, response and shared operation
deadlines to CRM and Inventory calls. The validated request correlation
identifier is forwarded to both. The acceptance path performs no
application-level retries. Durable outbox publication, acknowledgements
and retry ownership are part of subsequent integration.

## Phase 8 Operational Behavior

Publishers require a positive broker confirmation and a routable
mandatory publication before recording success. Consumers acknowledge
after database commit or durable deduplication. Retry and dead-letter
transfers also require confirmation before the source is acknowledged.
An uncertain outcome can cause duplicate delivery, which is handled
by idempotent business processing. See the
[Phase 8 verification record](phase-8-verification.md).


## Identity provider unavailability

Liveness has no identity, broker or database dependency. Readiness reports
the database state. A valid access token may be verified using a cached signing
key. An expired access token or an unavailable required signing key fails
closed. Middleware stops using cached service tokens before expiration. A
failed fresh token grant consumes the existing dependency deadline and returns
a controlled error without accepting an order or recording its idempotency
key. The same key may be used after recovery. See [Phase 9 verification](phase-9-verification.md).
