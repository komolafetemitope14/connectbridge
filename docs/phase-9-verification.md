# Phase 9 verification

This record covers Keycloak infrastructure and identity provisioning (9.1–9.5) and application authentication and authorization (9.6–9.10).

## Compatibility

The official Keycloak 26.8.2 release includes security fixes and publishes an OpenJDK 21 container. Keycloak lists PostgreSQL 18.x as supported. The OCI image index is pinned to `sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3`. The registry advertises Linux amd64, arm64 and ppc64le. The amd64 manifest is `sha256:75b5c435a83b530caba5923922f93d47b2e3f8b4ad9e79200581122996653e55`. The identity database uses the existing local ConnectBridge PostgreSQL 18 image built from the pinned Alpine base in `database/postgresql/Dockerfile`. [Release](https://www.keycloak.org/2026/11/keycloak-2682-released) · [Supported configurations](https://www.keycloak.org/server/supported-configurations) · [Container sizing](https://www.keycloak.org/server/containers)

## Local operation

From the repository root:

```bash
python3 identity/keycloak/provision.py
docker compose --env-file deployment/docker/.env.phase9 -f deployment/docker/compose.phase9.yaml up -d --wait
python3 identity/keycloak/verify.py
docker compose --env-file deployment/docker/.env.phase9 -f deployment/docker/compose.phase9.yaml stop
```

The verifier needs Python's `cryptography` package. Bootstrap material is generated once. The environment and test identity files have mode 0600. The realm import is read-only and accessible to the container through a direct bind mount from a host directory with mode 0700. Preserve the private bootstrap material with the database. Startup import skips an existing realm. Subsequent changes to a provisioned realm require a deliberate admin operation. Check container readiness and database connectivity if startup fails. Keep expanded Compose output, browser network captures and container environment dumps private.

The `connectbridge-phase9-validation` project uses a dedicated named volume and a private database network. The `keycloak` role owns only `cb_identity` and manages its schema. The database has no published port. Keycloak runs as UID 1000 and listens on host loopback port 8090. The database runs as UID 70. The internal management interface provides liveness and readiness. Compose gates on database readiness and Keycloak readiness.

Local HTTP carries credentials and bearer tokens over loopback and Docker networking. Use a trusted workstation and trusted Docker users. Production requires TLS, tightened network access, managed secret delivery, backup and restore procedures and an availability design. The local bootstrap administrator is for setup and recovery. The realm identity-admin role is represented by the Keycloak `realm-management/manage-users` client role.

## Realm permissions

| Identity | Access token audience | Permissions |
| --- | --- | --- |
| order-user | cb-orders-api | orders-submit, orders-read-own |
| inspector | cb-orders-api | operations-inspect |
| replay-operator | cb-orders-api | operations-inspect, messaging-replay |
| identity-admin | cb-orders-api | No business permissions. Identity administration through the Keycloak Admin Console. |
| middleware-crm | cb-crm-api | customers-read |
| middleware-inventory | cb-inventory-api | inventory-check |

The public `cb-cli` client uses Authorization Code with PKCE S256 and an exact redirect URI of `http://127.0.0.1:8091/callback`. Machine clients use separate credentials with one audience each. The explicit permissions claim is scoped per client. The realm uses five-minute access tokens, a 60-second authorization-code lifetime, and refresh token rotation.

## Application integration design

All four services use Spring Boot-managed Spring Security 7.1.3 JWT resource servers. Stateless authentication requires an RS256 access token with the exact realm issuer, a single expected audience, expiration, subject and authorized party. A future not-before timestamp is rejected. The default issuer is `http://127.0.0.1:8090/realms/connectbridge`. When connecting applications to the Docker identity network, set `CONNECTBRIDGE_OIDC_JWKS_HTTP_URL` to `http://keycloak:8080/realms/connectbridge/protocol/openid-connect/certs` and set Middleware’s `CONNECTBRIDGE_OIDC_TOKEN_HTTP_URL` to the same base with `/token`. Keep issuer validation on the canonical frontend URL. [Keycloak hostname configuration](https://www.keycloak.org/server/hostname) · [Spring Security JWT resource servers](https://docs.spring.io/spring-security/reference/servlet/oauth2/resource-server/jwt.html)

The permission matrix denies unspecified method and path combinations. The only anonymous API requests are the GET liveness and readiness probes. CSRF is disabled because API authentication uses explicit Authorization headers without session or cookie authentication. Cross-origin browser access is not configured. Missing or unusable authentication yields a sanitized RFC 9457 HTTP 401 and Bearer challenge. Verified authentication with insufficient authority yields HTTP 403 and a scope challenge. Security decision logging uses the correlation context and excludes credentials and raw JWTs.

Order ownership and idempotency use an `oidc:`-prefixed SHA-256 digest of the length-prefixed, verified issuer, subject and authorized party. This reuses the existing indexed scope layout and stays stable when a token is renewed. Old `local-development` orders remain outside all OIDC scopes and require manual reconciliation if ownership migration is ever authorized. Missing or out-of-scope order IDs both return HTTP 404 to an authenticated order reader.

Middleware uses separate Client Credentials grants for CRM and Inventory and never forwards the incoming user token. Set `CONNECTBRIDGE_CRM_CLIENT_SECRET` and `CONNECTBRIDGE_INVENTORY_CLIENT_SECRET` only in Middleware. Each client caches its token in memory until five seconds before expiration and serializes refresh within the existing dependency deadline. Acquisition failures are controlled and do not enter the Camel business retry loop. Cache misses and JWKS fetches are bounded. An unexpired JWT can still validate against a cached signing key during an identity provider outage. A cold or unknown signing key with unavailable JWKS fails closed, as does an expired token. An uncached machine grant failure yields a controlled dependency error. Liveness excludes external dependencies. Readiness retains the database check, leaving authentication to fail closed per request while valid cached credentials remain usable.

Billing requires audience `cb-billing-api` and `invoice:read`. Obtain this audience with `cb-billing-cli` and the same local PKCE callback. Only the operations inspector receives the permission. For existing realms, run `python3 identity/keycloak/reconcile-billing.py` and supply an authorized short-lived Keycloak admin access token through its hidden prompt or private standard input. This adds the Billing clients and mappings through the Admin API. It preserves principal IDs, existing credentials and signing keys.

Middleware's dead-letter inspection and replay API requires `operations-inspect` and `messaging-replay`, respectively. The old broker CLI entry point is replaced by `bash messaging/rabbitmq/replay inspect requests` or `bash messaging/rabbitmq/replay replay requests EVENT_ID REASON` against the authenticated HTTP API. Supply the access token via the hidden prompt or private standard input. The broker operator password is provided only to Middleware with `CONNECTBRIDGE_REPLAY_BROKER_PASSWORD`. Set `CONNECTBRIDGE_REPLAY_AUDIT_PATH` to a file in a private, writable persistent directory. Auditing records the verified issuer and subject, action, event, reason, timestamp and outcome. Publishing still requires a positive confirm and routability before acknowledging the original. Local users with access to the deployment credentials, the running service account or Docker administration can exercise privileged broker access. Keep these local privileges restricted.

## Security scan

Trivy 0.76.2 updated its vulnerability database and scanned the pinned amd64 Keycloak image for vulnerabilities and secrets. Counts are package-level findings.

| Severity | Findings | Fix version listed | No fix version listed |
| --- | ---: | ---: | ---: |
| Critical | 0 | 0 | 0 |
| High | 5 | 4 | 1 |
| Medium | 33 | 10 | 23 |
| Low | 33 | 1 | 32 |
| Unknown | 0 | 0 | 0 |
| Total | 71 | 15 | 56 |

The four High findings with listed fixes affect SQLite libraries (three) and Guava (one). Trivy lists an Android variant as the Guava fix, so applicability to the bundled server library needs confirmation. The OpenJDK finding (CVE-2026-91403) has no listed fix. The image is the upstream release as published. No packages were replaced independently and no findings were suppressed. Review updated official image releases before production use. The image and versionable identity source and Compose secret scans found zero secrets.

## Runtime results

Both containers reached healthy state with the final realm configuration. The liveness and readiness probes passed independently. Running UIDs were 1000 for Keycloak and 70 for PostgreSQL. PostgreSQL reported version 18.7. The application login has no superuser, database creation, role creation or replication privileges and cannot connect to the maintenance database. The realm identity administrator had the intended `manage-users` assignment.

`python3 identity/keycloak/verify.py` passed all four interactive Authorization Code with S256 PKCE cases and both service-account Client Credentials cases. The tests checked RS256 signature against JWKS, exact issuer, subject, authorized party, single audience, five-minute expiration and exact permissions. Keycloak rejected an absent PKCE challenge, a redirect URI mismatch, implicit flow, the password grant and client credentials for the public client. A request from the Docker identity network discovered the same frontend issuer and the internal JWKS URL. After stopping and starting both containers, every token case passed again and all six subject identifiers and the signing key ID matched the saved baseline.

An earlier bootstrap volume was retained while the final configuration was validated with a separate fresh volume. Keycloak needs the `basic` client scope to emit the stable `sub` claim for interactive access tokens. Local user profiles are complete at initial import so the Authorization Code flow needs no profile completion prompt. [Keycloak upgrade guide](https://www.keycloak.org/docs/26.8.2/upgrading/)

`docker stats --no-stream` recorded Keycloak at 550.3 MiB of 1,200 MiB (0.25% CPU) and PostgreSQL at 57.75 MiB of 256 MiB (0.05% CPU). These are point-in-time samples after token verification. The filesystem showed 76 GiB available. Shell and Python syntax checks passed. Trivy's misconfiguration scanner detected zero supported configuration targets for this Compose file. Compose's own configuration validator checked it. No service build or Maven regression was run for this infrastructure-only assignment.

## Assignment B verification

Java 21 `mvn -B -o -f services/pom.xml clean verify` completed against the isolated Phase 9B PostgreSQL and RabbitMQ services. The Surefire XML reports contain **93 tests, zero failures, errors or skips**. The module counts were HTTP support 16, CRM 13, Inventory 13, Messaging support 10, Billing 6 and Middleware 35. Tests validated JWT signature, algorithm, issuer, single audience, token type, required identity claims, expiration and not-before behavior. Endpoint tests covered sanitized authentication and authorization challenges, cross-user and cross-client ownership and idempotency, test machine credentials and replay denial. JWT decoder tests verified that a known key still works after JWKS shutdown and an unknown key fails closed. The first regression exposed query logging at Security DEBUG. The final run passed with the Security logger at INFO and the original sensitive-data assertions intact.

The existing Keycloak realm was reconciled twice through the Admin API. Verification confirmed all six saved principal subjects and the signing key ID remained the same. All four packaged JARs became ready. A real user submitted an order through Middleware, which authenticated to CRM and Inventory with the dedicated machine identities. RabbitMQ delivered the billing workflow and the completed order referenced the actual invoice. Fresh-token idempotency returned the original order. A distinct Keycloak principal with read permission received HTTP 404 on the owner's order. Billing denied incorrect audiences and users lacking the invoice permission. Inspector-only invoice retrieval, inspection, unauthorized replay rejection and an authenticated empty-queue replay attempt with a durable audit actor all passed. The empty-queue scenario exercised authorization and auditing. It did not republish a delivery.

During an actual Keycloak stop, all four application liveness and readiness probes stayed healthy. A valid cached key authenticated an existing access token, and the cached machine tokens supported another order submission. After Keycloak recovered, a new Authorization Code login succeeded. Cold JWKS failure and future or expired claims were exercised through automated decoder tests. A live outage extending beyond machine token expiry was not exercised. Application testing used packaged JARs and containerized infrastructure. Application images were not rebuilt during Assignment B.

For reproducibility, start the existing identity Compose project. Use the Phase 8 Compose files with project name `connectbridge-phase9b` to start only `db rabbit` on fresh or dedicated project volumes. Load the private Phase 8 environment in the launch shell and run the Java 21 Maven command above. Then run `python3 identity/keycloak/run-application-verification.py --identity-outage`. The optional second-reader scenario uses a private `data/phase9-keycloak/phase9b-readonly-user.json` with local test credentials from a separate realm user assigned only `orders-read-own`. The runner starts JARs sequentially, uses 192 MiB max Java heap per service and stops them on exit. It recorded RSS of approximately 235 MiB for CRM, 228 MiB for Inventory, 267 MiB for Billing and 281 MiB for Middleware (approximately 990 MiB combined). Stop the named Compose projects without removing volumes.

Trivy found zero source secret findings in the versionable Assignment B changes and zero vulnerability findings in the offline packaged JAR scan. The Keycloak image findings remain open for Assignment C, including 71 total, five High and 15 findings with listed fixes. Trivy's Compose misconfiguration scanner provided no coverage.

A separate infrastructure snapshot taken after recovery recorded 492.2 MiB for Keycloak, 39.53 MiB for identity PostgreSQL, 53.89 MiB for application PostgreSQL and 113.3 MiB for RabbitMQ. The JAR and infrastructure measurements are point-in-time samples taken at different points in the run.

## Assignment C final security validation

The official Keycloak `26.8.2` and security rebuild tag `26.8.2-3` resolved to the same pinned upstream OCI index. The rebuild already carried Red Hat OpenJDK 21.0.13.1 and did not remove the remaining SQLite findings. The local Linux amd64 image retains the official Keycloak distribution and applies the Red Hat-signed `sqlite-libs-3.34.1-12.el9_9` RPM. The build verifies a pinned RPM checksum, checks its vendor signature, updates the library in the upstream root filesystem, and retains the updated package database. [Keycloak security rebuild](https://www.keycloak.org/2026/11/java4shell-vulnerability-cve-2026-114938) · [Red Hat SQLite advisory](https://access.redhat.com/security/cve/cve-2026-119373)

| Image scope | Before by severity | After by severity | Findings with fixes before → after |
| --- | --- | --- | --- |
| Keycloak 26.8.2 | 5 High, 33 Medium, 33 Low (71) | 2 High, 27 Medium, 33 Low (62) | 15 → 6 |
| Each business application | 55 Medium, 15 Low (70) | 38 Medium, 15 Low (53) | 17 → 0 |

All scans showed zero Critical findings and zero image secret findings. The decline in application image findings comes from exact Ubuntu Noble revisions of SQLite and util-linux packages, installed through the signed distribution repositories. Trivy reported zero findings in the effective Maven dependency scan, packaged JAR scan and versionable source secret scan. Trivy's Compose misconfiguration scanner did not support the manifests.

The two remaining High findings in Keycloak are Guava CVE-2026-102554 and Red Hat OpenJDK CVE-2026-91403. The Guava library has a patched JRE release. The affected code requires attacker-controlled native Java deserialization, which the tested PKCE, client credentials and local-cache workflow does not use. No Keycloak release with the Guava fix was verified. Red Hat rates the Java certificate-validation finding lower than Trivy and Trivy lists no fixed RPM for this image. The local deployment uses HTTP, PostgreSQL on a private network and no external TLS identity brokering. Treat these assessments as scoped to the tested configuration. They do not rule out exposure in other deployments. [Guava advisory](https://github.com/google/guava/security/advisories/GHSA-xxph-c9ww-hj94) · [Red Hat OpenJDK advisory](https://access.redhat.com/security/cve/cve-2026-91403)

The remaining fixes listed by Trivy are three Medium and one Low MariaDB driver findings and one Medium OpenTelemetry tracing finding. PostgreSQL is the active backend and tracing is disabled. Keep these findings open until a verified upstream image incorporates the fixes. Bundled Java libraries remain vendor-managed. Review the remaining findings before any production or externally accessible deployment. [Keycloak tracing configuration](https://www.keycloak.org/server/all-config#category-tracing) · [OpenTelemetry advisory](https://github.com/advisories/GHSA-ccrj-gw8r-854m)

### Locked local deployment

The final local OCI digests are recorded in [phase9-images.env](../deployment/docker/phase9-images.env). The lock references the tested local artifacts. It requires those images in the local Docker store. Build using the pinned inputs and recorded package versions, then regenerate and rescan the lock when the image artifacts change.

```bash
python3 identity/keycloak/prepare-apps.py
kc=(docker compose --env-file deployment/docker/.env.phase9 \
  --env-file deployment/docker/phase9-images.env -f deployment/docker/compose.phase9.yaml)
cb=(docker compose -p connectbridge-phase9c --env-file deployment/docker/.env.phase8 \
  --env-file deployment/docker/phase9-images.env -f deployment/docker/compose.yaml \
  -f deployment/docker/compose.phase8.yaml -f deployment/docker/compose.phase9-apps.yaml)
"${kc[@]}" config --quiet
"${cb[@]}" config --quiet
"${kc[@]}" up -d --wait --no-build --pull never
for service in db rabbit crm inventory billing middleware; do
  "${cb[@]}" up -d --wait --no-build --pull never "$service"
done
```

The separate identity Compose project keeps its existing realm and PostgreSQL volume. Only Keycloak and the business applications join the identity backchannel. PostgreSQL for identity has no host port. The published interfaces bind only to host loopback. Application containers run as UID 10001 with read-only roots, dropped capabilities and no-new-privileges. Middleware alone consumes the generated machine and replay credentials file (0600), and its replay audit lives in a persistent writable directory owned by UID 10001 (0700). Compose validation and this review were performed without printing resolved credentials. Local access assumes trust in host and Docker administrators.

### Regression and failure recovery

Java 21 `mvn -B -o -f services/pom.xml clean verify` passed **93 tests**, zero failures, errors or skips, against the isolated Phase 9C PostgreSQL and RabbitMQ. The Surefire counts were HTTP support 16, CRM 13, Inventory 13, Messaging support 10, Billing 6 and Middleware 35. Live container verification confirmed rejected malformed, tampered and wrong-audience JWTs, order ownership isolation, idempotent reuse after token renewal, separate service credentials, asynchronous Billing and inspector-only invoice access. Cross-client ownership and idempotency isolation remain covered by the authenticated Middleware regression tests.

The replay verifier raised a controlled PostgreSQL rollback until the request exhausted retries and reached the DLQ. Anonymous and inspector replays were rejected. The replay operator confirmed the same event on its original route, observed acknowledgement and an empty DLQ, and found exactly one processed event and invoice. Its audit recorded the verified issuer and subject and the started, confirmed, acknowledgement and empty outcomes. The separate recovery verifier accepted an order during RabbitMQ downtime, verified it and its outbox were pending, and completed it exactly once at the business layer after restart. Middleware liveness stayed up during PostgreSQL downtime, readiness reported 503, and the completed order and invoice remained available after recovery.

The outage fixture shortened only the two machine clients' real access-token lifetimes to 35 seconds. It verified warm machine credentials worked before expiry, fresh grants failed within four seconds after expiry, all four liveness probes stayed up, and the failed attempt created no idempotency record. The same order key succeeded after recovery. The effective five-minute lifetimes were restored and verified through fresh token issuance. No testing fixture turned off authentication.

The locked PostgreSQL image had zero findings. The unchanged RabbitMQ image had 79 Medium and five Low findings (84 total), including 16 package findings with listed fixes. The broker findings are from its Ubuntu base, with the listed fixes in the util-linux package family. This rescan was informational and did not change the Phase 8 broker image. Both images had zero secret findings.

The final locked-stack snapshot used 488.6 MiB for Keycloak, 38.45 MiB for identity PostgreSQL, 71.23 MiB for application PostgreSQL, 103.3 MiB for RabbitMQ, 225.7 MiB for CRM, 231.4 MiB for Inventory, 232.1 MiB for Billing and 275.8 MiB for Middleware (about 1.63 GiB combined). These are point-in-time Docker memory readings. Start the services sequentially on this workstation. Stop both Compose projects with `"${cb[@]}" stop` and `"${kc[@]}" stop` so their database, broker and audit volumes remain available.

The final digest-locked recovery check also reclaimed an expired outbox lease
for a controlled order and republished its stable event ID. The broker request
queue drained, Billing retained one processed event record and one invoice,
and PostgreSQL restart preserved the completed order. Runtime inspection
confirmed the application digests, UID, read-only root and dropped capabilities.
Phase 9 is accepted for the tested local topology. Kong integration is pending.
