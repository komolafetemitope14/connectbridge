# Phase 7 Apache Camel middleware integration

## Compatibility and deployment

Middleware imports the Apache Camel Spring Boot BOM at 4.22.3 and
declares the minimal Camel Spring Boot Engine and Direct starters. The reactor retains
Spring Boot 4.1.3, Java 21 and Maven 3.9.12. Apache Camel's 4.22.3 release
notes identify the Spring Boot 4.1.3 upgrade.
[Apache Camel 4.22.3 release notes](https://camel.apache.org/releases/release-4.22.3/)

## Routes

| Route ID | Direct endpoint | Responsibility |
|---|---|---|
| `order-enrichment` | `direct:order-enrichment` | Validate the order, orchestrate the gateway calls, reject inactive customers and hand off canonical priced items |
| `crm-eligibility` | `direct:order-customer` | Look up a customer and validate the identity and eligibility response |
| `inventory-availability` | `direct:order-inventory` | Verify availability and requested item consistency, then enrich with authoritative prices |
| `priced-order-json-to-xml` | `direct:priced-order-json-to-xml` | Validate canonical JSON and encode the versioned XML representation |
| `priced-order-xml-to-json` | `direct:priced-order-xml-to-json` | Parse and validate XML, then translate it to canonical JSON |

The routes use synchronous Request-Reply, Message Validation,
Content-Based Router, Content Enricher and Message Translator.
Spring Boot discovers the route builder and manages startup and
shutdown. Only Middleware packages Camel.

OrderService checks durable idempotency before entering Camel.
Spring JDBC starts the acceptance transaction only after enrichment
returns. The existing transaction still covers the order, items,
idempotency record, audit record and outbox entry. The order remains
pending until a valid billing result is applied.

### Canonical handoff

ConnectBridge's HTTP partners use JSON. The internal priced-order
handoff exercises a versioned XML adapter contract suitable for
legacy enterprise systems that consume order documents. Both
translation directions run on the live order path before
persistence. This lets an internal XML integration use the same
schema and validations without adding a public endpoint or changing
the current JSON or billing event contracts.

```json
{"customerId":"CUST-001","currency":"USD","items":[{"productId":"PROD-002","quantity":2,"unitPrice":12.35}]}
```

```xml
<pricedOrder version="1" customerId="CUST-001" currency="USD">
  <item productId="PROD-002" quantity="2" unitPrice="12.35"/>
</pricedOrder>
```

Prices use BigDecimal and keep their monetary precision. Both formats
validate IDs, unique items, quantities, USD and price precision. XML
uses the bundled version 1 schema. The parser disallows document
types, external entities, external DTDs and schemas, and XInclude.
Both decoders limit the payload to 128 KiB.

## Dependency deadlines and retries

| Environment variable | Default |
|---|---|
| `CB_CONNECT_TIMEOUT` | 500 ms |
| `CB_RESPONSE_TIMEOUT` | 2 s |
| `CB_OVERALL_TIMEOUT` | 3 s across both dependencies and translation |
| `CB_MAX_RETRIES` | 3 |
| `CB_INITIAL_RETRY_DELAY` | 50 ms |
| `CB_MAX_RETRY_DELAY` | 250 ms |

The Camel dependency processors own application retries. Camel's
default error handler has zero redeliveries, and the HTTP gateway
has one send operation per invocation and disables redirects. CRM
GET and Inventory POST availability checks are read-only operations.
The retry policy covers transport failures, timeout, HTTP 408, 429,
500, 502, 503 and 504 with bounded exponential backoff and jitter.
It honors valid Retry-After seconds or HTTP dates when the hint
still leaves a full response budget. Business rejections, unexpected
dependency contracts and authentication/authorization responses
exit without retries. The shared deadline uses monotonic time.

The HTTP filter's validated correlation identifier travels as a Camel
exchange property and as X-Correlation-ID on each HTTP attempt.
The synchronous route invocation scopes MDC and restores the calling
thread's previous value in a finally block. The HTTP client buffers the
response on its own threads and performs no request-context logging
there. The acceptance response still preserves the originating
correlation ID, while replay response headers identify the current
request.

The Camel bridge propagates controlled ApiFailure reasons to the
existing RFC 9457 advice. Timeout maps to 504 and dependency
unavailability or unexpected dependency configuration maps to 503.
Business rejections retain their original HTTP status and code.
Retry logs carry dependency, attempt, correlation and error code
without headers or bodies.

## Reproducing the verification

Use Java 21, the ignored development credentials file and a separate
Compose project. Keep the Phase 6 project stopped because the local
ports overlap. CRM, Inventory, Billing and PostgreSQL can reuse their
approved images.

```bash
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export COMPOSE_PROJECT_NAME=connectbridge-phase7
export CB_MIDDLEWARE_IMAGE=connectbridge-phase7/middleware:0.1.0
cb=(docker compose --env-file deployment/docker/.env.phase6 -f deployment/docker/compose.yaml)
"${cb[@]}" up -d --wait --no-build db
set -a
source deployment/docker/.env.phase6
set +a
MAVEN_OPTS=-Xmx512m mvn -B -o -f services/pom.xml clean verify
python3 tests/reliability/verify-phase-6.4.py
python3 tests/reliability/verify-phase-6.py jars
"${cb[@]}" build middleware
for service in crm inventory billing middleware; do
    "${cb[@]}" up -d --wait --no-build "$service"
done
python3 tests/reliability/verify-phase-6.py containers
"${cb[@]}" exec -T db psql -X -U connectbridge_admin -d postgres \
  < tests/reliability/verify-phase-6-database.sql
"${cb[@]}" stop
```

Use Maven online for the initial Camel artifact resolution. For a
startup failure, check the five route IDs in Middleware logs, the
service health probes and the effective POM. For dependency failures,
filter structured logs by correlation ID and look for the controlled
retry fields. A new request may fail while a committed replay still
succeeds. Retry budgets and the outbox can be inspected independently.

## Boundaries and limitations

Retry delays occupy the synchronous request thread. The bounded
overall deadline applies to enrichment, while the existing JDBC
timeouts govern the separate acceptance transaction. There is no
external XML partner configured in the local stack. Phase 8 can
connect RabbitMQ to the durable outbox and existing event handlers.
Phase 7 leaves all transport, broker redelivery and dead-letter
configuration to that milestone.

## Observed verification

The final Java 21 Maven `clean verify` completed in 45.6 seconds.
Surefire reported 80 passed with zero failures, errors or skips,
retaining all 65 Phase 6 tests.

| Module | Tests |
|---|---:|
| HTTP support | 15 |
| CRM | 13 |
| Inventory | 13 |
| Billing | 5 |
| Middleware | 34 |

The 15 new cases used the real Camel context and loopback dependency
fixtures. They verified route start, stop and restart, canonical
round trips, malformed input and DTD rejection, retry exhaustion,
authorization failure without retry, Retry-After that fits and exceeds
the budget, dependency recovery, and concurrent correlation and MDC
isolation. Persistence assertions used actual PostgreSQL 18.7. The
fixture-based tests differ from the real-service JAR and container
workflows, which use the actual CRM and Inventory services.

Official Maven parent metadata reports Spring Boot 4.1.3 for Camel
4.22.3. The effective POM and packaged JAR confirmed that alignment.
The Engine and Direct starters packaged 23 Camel libraries, all at
4.22.3. CRM, Inventory and Billing packaged zero Camel libraries.

All eight packaged foundation checks and the four-service JAR
workflow passed. Camel started and shut down all five routes on
SIGTERM. The smoke harness now waits for overall health because
Tomcat can open the listening port before Camel finishes startup.
The JAR workflow accepted a USD 24.70 order using Inventory's
USD 12.35 unit price and kept the pending outbox and original
idempotent response across Middleware restart. A point-in-time
sample measured about 875 MiB combined RSS for the four JVMs,
including 253 MiB for Middleware.

### Security scans

Trivy 0.76.2 reported zero Maven dependency and packaged JAR
vulnerability findings and zero source secret findings. The rebuilt
Middleware image reported 55 medium and 15 low findings, all in
Ubuntu 24.04 base packages. It reported zero critical or high
findings and zero secrets. Trivy listed no fixes for these package
findings. The counts match the Phase 6 Middleware image and no
vulnerability findings were filtered. Final reports are
`logs/phase-7-final-*.json`.

### Real-service container results

The rebuilt Phase 7 Middleware image and the four reused supporting
images became healthy. The real-service workflow verified authoritative
prices, order and invoice APIs, replay and idempotency conflict.
A Middleware restart preserved the order and original acceptance.
Stopping CRM yielded HTTP 503 for new requests while a committed
replay remained HTTP 202. New submissions recovered 4.19 seconds
after CRM reported healthy. Stopping PostgreSQL caused HTTP 503 for
readiness and order lookup while liveness stayed healthy. PostgreSQL
restart restored readiness and preserved the order. The SQL checks
again verified grants, constraints and indexes.

The final snapshot measured about 908 MiB across all five containers,
including 246.6 MiB for Middleware. Each container had a 512 MiB
limit. The Phase 7 stack used a new database volume and was stopped
after testing. Both Phase 6 database volumes were retained. Terraform,
Ansible and Kind configuration was outside this change.

Evidence includes `logs/phase-7-final-maven.log`,
`logs/phase-7-effective-pom.xml`, `logs/phase-7-foundation.log`,
`logs/phase-7-jars.log`, `logs/phase-7-containers.log`,
`logs/phase-7-camel-container.log`, `logs/phase-7-database.log`
and per-module Surefire XML.
