# Phase 6 Spring Boot application development

## Implementation

| Service | Implemented behavior |
|---|---|
| CRM | Customer lookup, active and inactive demo data, identifier validation and controlled 404s |
| Inventory | Product lookup and batch availability with authoritative USD prices, input validation and read-only stock |
| Billing | Invoice lookup and transactional internal billing processing with uniqueness per order, message deduplication and completion outbox |
| Middleware | Durable order acceptance, order lookup, request fingerprinting, idempotent replay, CRM and Inventory HTTP calls, validated billing result transitions and audit history |

Spring JDBC keeps transaction boundaries and SQL constraints explicit.
Middleware checks for a committed replay before calling dependencies.
A concurrent loser rolls back its order and items before reading the
committed winner. Billing and billing-result processing atomically
commit the deduplication record with business changes. The Phase 6
services expose no HTTP invoice creation or billing result endpoint.

## Local setup

Commands below run from the repository root.

```bash
python3 deployment/docker/generate-env.py
cb=(docker compose --env-file deployment/docker/.env.phase6 -f deployment/docker/compose.yaml)
"${cb[@]}" config --quiet
"${cb[@]}" build db
"${cb[@]}" up -d --wait db

set -a
source deployment/docker/.env.phase6
set +a
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
MAVEN_OPTS=-Xmx512m mvn -B -f services/pom.xml clean verify

python3 tests/reliability/verify-phase-6.4.py
python3 tests/reliability/verify-phase-6.py jars

COMPOSE_PARALLEL_LIMIT=1 "${cb[@]}" build crm inventory billing middleware
for service in crm inventory billing middleware; do
    "${cb[@]}" up -d --wait --no-build "$service"
done
python3 tests/reliability/verify-phase-6.py containers
"${cb[@]}" exec -T db psql -X -U connectbridge_admin -d postgres \
  < tests/reliability/verify-phase-6-database.sql
"${cb[@]}" stop
```

The generator creates an ignored environment file with mode 0600.
Development ports are loopback only. PostgreSQL listens on 55432 and
the four APIs on 8081 through 8084. JARs and application containers use
the same host ports, so run the JAR scenario before starting the
application containers. If a local port is occupied, check its owner
before starting any service. Flyway errors should be investigated through
the service log and that database's migration history.

Use `CB_DB_URL`, `CB_DB_USER`, `CB_DB_PASSWORD`, `CB_MIGRATION_USER` and
`CB_MIGRATION_PASSWORD` for per-process database overrides. Middleware
uses `CB_CRM_URL`, `CB_INVENTORY_URL`, `CB_CONNECT_TIMEOUT`,
`CB_RESPONSE_TIMEOUT` and `CB_OVERALL_TIMEOUT`. The Compose project
retains its data volume after a stop. The initial Bookworm volume is
retained separately from the Alpine volume.

## Scope boundaries

The Compose environment uses startup Flyway credentials in each
application container in addition to separate runtime credentials.
Production can run migrations as a distinct operation. Local HTTP
and the fixed development client scope apply until the designated
authentication and gateway phases. JAR graceful shutdown was checked
with idle servers. Camel routing is the next milestone. RabbitMQ
transport and outbox delivery follow in Phase 8.

## Security scan workflow

Trivy 0.76.2 uses the project-local cache under `logs/trivy-cache`.
The vulnerability and Java indexes must be downloaded before an
offline scan. The source scan excludes ignored local credentials,
database data, logs, and Git internals.

```bash
trivy filesystem --cache-dir logs/trivy-cache --scanners vuln \
  --offline-scan --skip-db-update services
trivy rootfs --cache-dir logs/trivy-cache --scanners vuln \
  --offline-scan --skip-db-update --skip-java-db-update services
trivy filesystem --cache-dir logs/trivy-cache --scanners secret \
  --skip-dirs logs --skip-dirs data --skip-dirs .git \
  --skip-files deployment/docker/.env.phase6 .
for image in postgres:18 crm:0.1.0 inventory:0.1.0 billing:0.1.0 middleware:0.1.0; do
    trivy image --image-src docker --cache-dir logs/trivy-cache \
      --scanners vuln,secret --offline-scan --skip-db-update \
      --skip-java-db-update "connectbridge-phase6/$image"
done
```

The PostgreSQL build starts from a digest-pinned official Alpine image
and applies updates from its configured package repositories. Rebuilding
later can pick up newer security updates, so rescan the resulting image.

The original Bookworm image produced 4 critical, 141 high, 258 medium,
206 low and 18 unknown findings, including a packaged default TLS
private key. The unmodified Alpine candidate still had a critical
finding in the `gosu` helper and fixable Alpine package findings.
The final derivative runs directly as UID/GID 70, so the upstream
privilege-transition helper can be removed. The database data paths
for the two variants are isolated.

## Final regression evidence

The final Java 21 and Maven 3.9.12 `clean verify` against PostgreSQL
18.7 completed in 45.9 seconds. Surefire reported 65 tests, with zero
failures, errors or skips.

| Module | Tests | Coverage |
|---|---:|---|
| HTTP support | 15 | Incoming correlation validation, duplicates, redispatch and MDC cleanup |
| CRM | 13 | Customer state and eligibility, HTTP errors, readiness and sensitive data protection |
| Inventory | 13 | Product and availability APIs, stock preservation, prices and input limits |
| Billing | 5 | Invoice API, event deduplication, concurrent billing and outbox rollback |
| Middleware | 19 | HTTP contract, fingerprints, replay, concurrent acceptance, pricing, billing results, transaction rollback and dependency failure |

The CRM, Inventory, Billing and Middleware suites execute against
real PostgreSQL. The Middleware suite uses loopback HTTP stubs for
CRM and Inventory timeout cases. Its packaged service checks use
the actual implementations. Billing and Middleware inject failures
at repository boundaries and assert the resulting committed state
in PostgreSQL.

The final PostgreSQL image initialized a fresh Alpine-specific volume.
Its process ran as UID/GID 70 with a `0700` data directory. Flyway
applied six versioned migrations across the four databases. The SQL
checks verified cross-service role isolation, owner and runtime grants,
status, amount and foreign-key constraints, and index plans for
idempotency and pending outbox lookup.

Eight executable JAR checks passed across the four services with
default and overridden settings. The real-service JAR workflow
verified health, production-shaped error responses, invoice lookup,
and a `24.70 USD` order using Inventory's `12.35 USD` unit price. It
confirmed the original acceptance response and pending outbox across
a Middleware process restart. The four JVMs used approximately
202–230 MiB RSS each in one combined local snapshot.

## Final security results

Counts are Trivy package findings. A CVE affecting several packages
can appear more than once. The vulnerability index was updated
2026-12-02 at 07:01 UTC. No vulnerability filters were applied.

| Final scan | Critical | High | Medium | Low | Unknown | Fix listed | Secrets |
|---|---:|---:|---:|---:|---:|---:|---:|
| CRM image | 0 | 0 | 55 | 15 | 0 | 0 | 0 |
| Inventory image | 0 | 0 | 55 | 15 | 0 | 0 |
| Billing image | 0 | 0 | 55 | 15 | 0 | 0 |
| Middleware image | 0 | 0 | 55 | 15 | 0 | 0 |
| Patched PostgreSQL image | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Maven dependency and Java archive vulnerability scans | 0 | 0 | 0 | 0 | 0 | 0 | — |
| Versionable source secret scan | — | — | — | — | — | — | 0 |

The application findings are Ubuntu base OS package findings. The
scan did not list available fixes. The PostgreSQL derivative updated
the affected Alpine packages and removed the unused `gosu` binary
while running the upstream database entrypoint as UID/GID 70. The
bridge build succeeded after slow package downloads. An alternate
build-network diagnostic encountered transient DNS failure and was
not used.

Evidence is retained in ignored files under `logs/`. The final
reports include `phase-6-final-regression.log`, the database, JAR,
and container `phase-6-final-*.log` files, and the Trivy JSON reports.
Surefire XML reports are under the individual service target directories.

## Final Compose validation

All four rebuilt application containers started and returned HTTP 200
for liveness and readiness. Each ran as UID 10001 with a read-only
root filesystem, all capabilities dropped and no new privileges.
The real-service workflow reproduced invoice lookup and durable order
acceptance. An application restart preserved the order. Stopping CRM
returned a controlled HTTP 503 for new submissions while committed
replays still returned HTTP 202. Stopping PostgreSQL caused readiness
and order lookup to return HTTP 503 while liveness stayed HTTP 200.
Restarting it restored readiness and preserved the order, and the
migration and database privilege checks passed again.

A local resource snapshot recorded 200–217 MiB per application
container and 80 MiB for PostgreSQL, about 915 MiB combined. Every
container was limited to 512 MiB. The sample is a point-in-time
observation. Terraform, Ansible, and Kind files were outside the change.
