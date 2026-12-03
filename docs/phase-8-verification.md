# Phase 8 RabbitMQ messaging

## Compatibility

The local broker derives from the official RabbitMQ 4.4.1 image
pinned by digest in its Dockerfile. It omits the unused Pebble binary
to remove a fixable Go runtime finding. Spring Boot 4.1.3 manages
Spring AMQP 4.1.3 and the RabbitMQ Java client 5.37.1. Only Billing
and Middleware import the shared Messaging support module.
[Official RabbitMQ release information](https://www.rabbitmq.com/release-information)

## Topology and credentials

The broker imports Compose-mounted definitions for the dedicated
`/connectbridge` virtual host. Application containers have no topology
configuration permission. Billing reads request deliveries and
Middleware reads result deliveries. Topic rules limit each to its
outgoing business keys and the retry and dead-letter keys for its
incoming flow. The local operator reads only the two dead-letter
queues and writes only through the two normal event routing keys.

| Exchange | Routing keys and queues |
|---|---|
| `connectbridge.events` | `billing.requests`, `billing.results` |
| `connectbridge.retry` | `billing.requests.retry.1` through `.3`, and the equivalent `billing.results.retry.*` queues |
| `connectbridge.dlx` | `billing.requests.dlq`, `billing.results.dlq` |

All three exchanges and all queues are durable. The queues are
single-node quorum queues. The source queues use RabbitMQ's
at-least-once dead-letter strategy with reject-publish overflow.
Retries expire after 2, 4 and 8 seconds by default and are transferred
back to the primary queues. Configure the base delay before initializing
the topology. The broker hostname stays stable across restarts to
retain the node's data. The management plugin is disabled and AMQP
is published on host loopback only. Broker, database and application
containers communicate on the isolated Compose network.
[Official quorum queue and dead-letter semantics](https://www.rabbitmq.com/docs/quorum-queues)

Local AMQP is unencrypted. The broker uses separate generated
passwords and stores salted hashes in the private mounted definitions.
The local operator identity is shared by anyone granted operator
credentials and host audit access. Phase 9 is the boundary for
enterprise identity and individual authorization.

## Reliable delivery

An outbox scheduler takes one short PostgreSQL lease with
`FOR UPDATE SKIP LOCKED`. The SQL statement ends before publication.
A random lease token fences subsequent writes and expired leases may
be reclaimed. Each attempt uses the stable business event ID and a
new publisher confirmation correlation ID. Mandatory publication
and confirms distinguish unroutable, negative and uncertain outcomes.
Only a positive confirm without a return changes the row to
`PUBLISHED`. Failed or uncertain rows retain an error code and
eligibility for retry. Bounded retry bursts use delayed cooldowns.
[Spring AMQP correlated confirms and returns](https://docs.spring.io/spring-amqp/reference/amqp/template.html)

Events use typed version 1 JSON with event ID, type, correlation ID,
order ID as transaction ID, a UTC timestamp and a validated business
payload. The consumer validates the envelope and AMQP metadata before
calling the existing transactional business handler. It acknowledges
after the handler returns. Duplicate events are processed idempotently.
The Billing advisory transaction lock serializes the terminal decision
per order, while database constraints enforce invoice and rejection
uniqueness. The opt-in local rejection policy
`CB_BILLING_REJECT_CUSTOMER` emits `BillingFailed` with
`BILLING_REJECTED` for a configured simulated customer. The default
is empty. Broker and database failures never trigger that policy.

A transient data or transaction failure moves the delivery to a
delayed retry queue. Malformed messages, business conflicts and
exhausted transient retries move to the flow's dead-letter queue.
Each transfer uses mandatory publication and confirms before the
original delivery is acknowledged. Uncertain transfers leave the
original recoverable. Repeated transfer failure falls back to the
quorum delivery limit and its at-least-once dead-letter policy.
When a transfer or acknowledgement is uncertain, duplicate messages
can occur. The system provides at-least-once delivery and idempotent
business processing.

## Startup and verification

From the repository root, keep earlier Compose projects stopped to
avoid loopback port conflicts. The Phase 8 project must use a separate
named database volume and broker volume.

```bash
python3 messaging/rabbitmq/generate-local.py
cb=(docker compose -p connectbridge-phase8 --env-file deployment/docker/.env.phase8 \
  -f deployment/docker/compose.yaml -f deployment/docker/compose.phase8.yaml)
"${cb[@]}" config --quiet
"${cb[@]}" build rabbit
"${cb[@]}" up -d --wait --no-build db rabbit
set -a
source deployment/docker/.env.phase8
set +a
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
MAVEN_OPTS=-Xmx512m mvn -B -f services/pom.xml clean verify
python3 tests/reliability/verify-phase-6.4.py
python3 tests/reliability/verify-phase-8.py jars
COMPOSE_PARALLEL_LIMIT=1 "${cb[@]}" build billing middleware
for service in crm inventory billing middleware; do
    "${cb[@]}" up -d --wait --no-build "$service"
done
python3 tests/reliability/verify-phase-8.py containers
python3 tests/reliability/verify-phase-8.py database
"${cb[@]}" stop
```

The regression uses the Phase 8 PostgreSQL and RabbitMQ instances.
The container failure tests use a test-only PostgreSQL trigger in
the isolated database and remove that fixture when each case ends.
Keep messaging disabled during the Phase 6.4 startup checks.

## Local replay

The following records the Phase 8 mechanism. Phase 9 replaces the credential-based CLI with the authenticated Middleware operations API. See [Phase 9 verification](phase-9-verification.md).

An authorized local operator supplies the operator password through
`CB_RABBIT_OPERATOR_PASSWORD`. Use only this credential for the replay
workflow. Build the Billing JAR first, then inspect or explicitly
replay the current head by event ID.

```bash
bash messaging/rabbitmq/replay inspect requests
bash messaging/rabbitmq/replay replay requests EVENT_ID 'Database service recovered'
```

Use `results` for the other flow. A mismatched or invalid head is
retained. Replay writes a forced local audit entry before publication,
and records confirm outcome before acknowledging. The audit uses
`data/phase8-rabbit/replay-audit.ndjson`. It records operator, event,
reason, timestamp and outcome. The original is kept when publication
is uncertain or unroutable, and a crash after confirm may result in a
duplicate. Reasons should contain operational context without secrets.
An invalid head needs reconciliation outside this tool.

## Troubleshooting

For a stuck order, inspect that order's outbox status, attempt count,
last error and lease expiry. Check broker health and queue depths with
`rabbitmqctl list_queues` inside the project broker container. A
`PUBLISHED` outbox event can still await consumer processing. Follow
its stable ID and correlation in the consumer logs and inspect the
appropriate dead-letter queue. Resolve the cause before replay. A
pending order remains pending through temporary infrastructure outages.

## Verification progress

- Official image digest resolved, scoped broker and PostgreSQL initialized.
- Boot-managed Java dependencies resolved and both transport endpoints compiled.
- Forward-only outbox migrations, bounded transport and operator replay implemented.
- Java 21 Maven `clean verify` passed 91 tests with no failures, errors,
  or skips. The packaged Billing and Middleware JARs contained
  Spring AMQP / Spring Rabbit 4.1.3 and `amqp-client` 5.37.1.
  CRM and Inventory contained none of these libraries.

| Module | Tests passed |
|---|---:|
| HTTP support | 15 |
| CRM | 13 |
| Inventory | 13 |
| Messaging support | 10 |
| Billing | 6 |
| Middleware | 34 |

The new tests include mocked negative confirmation, mandatory return,
confirmation timeout and failed transfer. Real RabbitMQ tests verify
persistent routing, redelivery and malformed-message quarantine. A
combined RabbitMQ and PostgreSQL test closes the delivery connection
after Billing commits and before acknowledging. The real broker
redelivers and Billing retains one invoice, one processed marker and
one result record. The original 80 tests remain in the regression.

## Security results

The original official RabbitMQ image included a fixable Go runtime
finding in `/usr/bin/pebble` (CVE-2026-97054). Inspection showed that
the Docker entrypoint runs RabbitMQ directly and the broker process
runs as the `rabbitmq` user. The derived image removes the unused
binary and was scanned again.

| Scan | Critical | High | Medium | Low | Fixes listed | Secrets |
|---|---:|---:|---:|---:|---:|---:|
| Final RabbitMQ image | 0 | 0 | 87 | 5 | 0 | 0 |
| Billing image | 0 | 0 | 55 | 15 | 0 | 0 |
| Middleware image | 0 | 0 | 55 | 15 | 0 | 0 |
| Maven dependencies and packaged JARs | 0 | 0 | 0 | 0 | 0 | — |
| Versionable source | — | — | — | — | — | 0 |

Trivy used the existing project-local cache. No vulnerability
filters were applied. The broker reported exactly the three
configured identities. Every queue was durable and quorum-backed,
and RabbitMQ reported the effective at-least-once dead-letter
policy for both primary queues and all six retry queues.

## Limits

The local deployment has one broker replica. Readiness in the HTTP
services remains based on their database and application state so
order acceptance can continue while the broker is unavailable.
Broker and consumer health must be checked alongside the queue and
outbox state. Retry attempt counts are per message copy. An uncertain
transfer can produce duplicates, so business deduplication remains
required even when the transport policy is exhausted.

## Packaged JAR and container evidence

All eight packaged foundation checks passed. The four real service
JARs completed an order through RabbitMQ, with the original
correlation identifier, one invoice and both outbox records marked
published. The Billing and Middleware images were rebuilt and ran
with the unchanged CRM, Inventory and PostgreSQL images.

| Container scenario | Observed result |
|---|---|
| Broker stopped during acceptance | HTTP 202 and pending database state. The original event published and completed after broker restart. |
| Publisher interruption after confirmation | Simulated by restoring an expired lease on a confirmed test row. The real publisher reused the ID and Billing retained one invoice. |
| Confirmed queue message during broker restart | Request remained queued while Billing was stopped and completed after Billing restarted. |
| Billing and Middleware restarted | Same completed order and invoice survived. |
| Database serialization failure | Invoice insertion and deduplication rolled back. A confirmed delayed retry survived broker restart and completed after fixture removal. |
| Retry exhaustion | Expected event moved to the request DLQ. Order stayed pending and no processed marker was committed. |
| Replay during broker outage and wrong head | Original remained in the DLQ and both attempts recorded outcomes. |
| Replay after recovery | Confirmed publication with the original ID, acknowledgement and audit succeeded. Repeating the command against the now-empty DLQ was rejected. |
| PostgreSQL container outage | Readiness and order lookup returned HTTP 503 while liveness stayed UP. Recovery restored the same order and invoice. |
| Explicit terminal rejection | Billing published `BillingFailed`. Middleware set the order to FAILED with no invoice. |

The first replay run exposed a CLI process exit issue after the
broker ACK and audit were already recorded. The fix made process
exit explicit after resource cleanup. The first retry observation
also missed the short TTL queue window, so the final check uses the
correlated confirmation log and verifies rollback in PostgreSQL.
Pre-existing synthetic billing-only fixtures from Maven can produce
quarantined results for unknown orders in the isolated test stack.
Those results are retained for inspection.

The final resource snapshot measured approximately 1,059 MiB for
the six containers, including 99.3 MiB for RabbitMQ and 250 MiB for
Middleware. The six containers each have a 512 MiB limit.

Final evidence is under the ignored `logs/` directory, including the
Maven, foundation, JAR, container, database-outage, broker and Trivy
reports. Surefire XML is under the module target directories. Negative
confirms, mandatory returns and uncertain transfers were injected in
Java tests. The real broker tests exercised connection loss, broker
restart and resumed queued delivery. The Phase 8 stack was stopped
after verification, and the Phase 6, Phase 7 and Phase 8 volumes were
retained.
