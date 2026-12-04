# Phase 10 verification

## 10.1–10.4 local gateway

The Phase 10A overlay runs Kong Gateway OSS 3.9.5 on Linux amd64. The official Ubuntu image index is pinned at `sha256:68befe568d7fa6b97106cce18c619659529a065c6ae9d7717b77e906bf216e9e`. The registry resolved the amd64 manifest to `sha256:5866385081be63f6a8b7fd88ccf4105254183e8223e4ff51eff769bda6e0ddae`. The OSS release line publishes DB-less support and ships standard open-source plugins such as correlation ID and basic rate limiting. These two proxy routes need no plugins. Keycloak and Spring Security continue to authenticate and authorize all matched business requests. [Official image tags](https://hub.docker.com/_/kong/tags) · [OSS changelog](https://github.com/Kong/kong/blob/master/CHANGELOG.md#395) · [DB-less mode](https://developer.konghq.com/gateway/db-less-mode/) · [Plugin compatibility](https://developer.konghq.com/plugins/compatibility/)

| Method | Public path | Local upstream |
| --- | --- | --- |
| POST | `/api/v1/orders` | `http://middleware:8080/api/v1/orders` |
| GET | `/api/v1/orders/{orderId}` | `http://middleware:8080/api/v1/orders/{orderId}` |

The declarative file is loaded from a read-only bind mount. Its method and whole-path constraints prevent catch-all routes and nested order paths. Kong preserves the upstream path and forwards the Authorization, Idempotency-Key and X-Correlation-ID headers. Middleware validates tokens and headers and controls response statuses and correlation values. Kong has a one-second connect timeout, five-second upstream read/write timeouts and no automatic upstream retries. Unmatched paths or methods receive a Kong 404.

Kong listens on host loopback at `127.0.0.1:8088`. Its gateway network contains only Kong and Middleware. Admin API, Manager, cluster and stream listeners are disabled. The readiness endpoint listens inside Kong on loopback at port 8100. The container uses UID/GID 1000, a read-only filesystem, private temporary filesystems, one worker, a 384 MiB cap, dropped capabilities and no-new-privileges. Kong uses no separate database. Applications retain their existing local Phase 9 loopback ports for testing and administration. Local HTTP trusts the workstation and Docker networks. TLS and direct-upstream access restrictions are outside this assignment.

## Operation

Run from the repository root with the Phase 9 image lock and private local environment files already prepared. Keep other ConnectBridge application stacks stopped to avoid loopback port conflicts.

```bash
kc=(docker compose --env-file deployment/docker/.env.phase9 \
  --env-file deployment/docker/phase9-images.env -f deployment/docker/compose.phase9.yaml)
cb=(docker compose -p connectbridge-phase10a --env-file deployment/docker/.env.phase8 \
  --env-file deployment/docker/phase9-images.env -f deployment/docker/compose.yaml \
  -f deployment/docker/compose.phase8.yaml -f deployment/docker/compose.phase9-apps.yaml \
  -f deployment/docker/compose.phase10.yaml)
"${cb[@]}" config --quiet
"${cb[@]}" pull kong
"${cb[@]}" run --rm --no-deps kong kong config parse /etc/kong/connectbridge.yaml
"${kc[@]}" up -d --wait --no-build --pull never
for service in db rabbit crm inventory billing middleware kong; do
  "${cb[@]}" up -d --wait --no-build --pull never "$service"
done
python3 gateway/kong/verify.py
"${cb[@]}" stop
"${kc[@]}" stop
```

After changing routes, parse the updated declarative file and recreate only Kong with `"${cb[@]}" up -d --no-deps --force-recreate --wait kong`. To recover from invalid configuration, restore an approved configuration and repeat the parse and recreate steps. For Kong 404s, verify method and path against the route table. For upstream failures, check Middleware readiness on the application stack and confirm both containers share the gateway network. Stop the Compose projects without removing volumes. The Phase 10A application database, broker and audit volumes are separate from earlier projects, and the existing Keycloak identity volume is reused.

## Verification evidence

- Kong reported version 3.9.5. The final declarative configuration passed `kong config parse`, and Compose passed `config --quiet`. An initial parser run caught the route schema's required `~/` regex prefix. The runtime negative cases confirmed that the corrected patterns did not match arbitrary prefixes or suffixes.
- A real Keycloak token submitted an order through port 8088. Middleware returned HTTP 202 with the original correlation header and order Location. Resubmission with the same idempotency key returned the same order. Gateway GET eventually returned `COMPLETED` with an invoice identifier after RabbitMQ delivered the billing workflow. A request without a token returned Middleware's correlated HTTP 401.
- Unknown paths, unsupported methods, nested paths, trailing POST slash, prefixed paths, direct CRM, Inventory or Billing API paths, replay, Actuator and the Admin API path all received HTTP 404 through the proxy.
- The Java 21 targeted regression ran `mvn -B -o -f services/pom.xml -pl http-support -Dtest=ResourceServerConfigurationTests,CorrelationFilterTests test`. Both Surefire test classes passed, totaling 16 tests with zero failures, errors or skips. The first sandboxed run could not bind the loopback JWKS fixture. The approved rerun passed without changing tests.
- The first healthy-stack snapshot measured Kong at 66.51 MiB of 384 MiB (0.85% CPU), Middleware at 268.8 MiB and Keycloak at 480.5 MiB. These are point-in-time samples. The validation stack was started sequentially.

## Security scan

Trivy 0.76.2, using the existing project database cache, reported 44 findings in the pinned Kong image (38 Medium, 6 Low, zero Critical or High). Seven Medium findings had a listed fix, all for CVE-2026-76642 across Ubuntu util-linux packages. The remaining 37 had no listed fix. The image reported zero secrets. The source scan covered the four versionable Assignment A files and reported zero secrets. The Kong image remains the upstream pinned release. Phase 9 image locks and residual findings are recorded separately and remain unchanged. [Phase 9 verification](phase-9-verification.md)

A gateway-only recreation loaded the same declarative file and passed the full proxy verifier again. Docker reported the loopback `/status/ready` probe healthy. Runtime inspection confirmed the proxy was the only published port and that Admin, Manager, TLS proxy and cluster ports were closed inside the container. Kong measured 64.08 MiB (0.40% CPU) after recreation. Both validation stacks were stopped with Compose `stop`, preserving all volumes.

## 10.5–10.10 gateway controls and isolation

The preceding sections record Assignment A. For the current stack use the same Compose commands with the Assignment B overlay and immutable local gateway image. Replace the earlier Kong pull command with the following build command when creating a new local artifact. Record and rescan the resulting digest before adopting it in the overlay.

```bash
docker build --platform linux/amd64 -t connectbridge-phase10/kong:3.9.5-noble \
  -f gateway/kong/Dockerfile gateway/kong
docker image inspect --format '{{index .RepoDigests 0}}' connectbridge-phase10/kong:3.9.5-noble
```

The tested Kong digest is `sha256:c92cf7dd9edaad6b9d1568b129aa7f9d2e89ce9f789c4a8b0c5980ef6a30b1cd`. The upstream OSS release is 3.9.5. Kong publishes a 3.9.5 security changelog. Its published 3.9 full-support and sunset dates apply to Kong Gateway Enterprise and do not establish an equivalent OSS support guarantee. A newer compatible maintained OSS release was not verified. [OSS changelog](https://github.com/Kong/kong/blob/master/CHANGELOG.md#395) · [Enterprise lifecycle](https://developer.konghq.com/gateway/version-support-policy/)

Keycloak issues tokens and Spring Security validates signature, issuer, audience, expiry and permissions. Kong forwards the Authorization header. No upstream trusts caller-provided identity headers. There is no paid or duplicate JWT plugin. The only enabled Kong plugins are the bundled OSS Rate Limiting, Request Size Limiting and Pre-Function plugins. [Plugin compatibility](https://developer.konghq.com/plugins/compatibility/) · [Kong 3.9.5 request size handler](https://github.com/Kong/kong/blob/3.9.5/kong/plugins/request-size-limiting/handler.lua)

| Route | Rate policy | Body policy |
| --- | --- | --- |
| Order submission | 20 requests per minute per observed IP | 64 KiB |
| Order retrieval | 120 requests per minute per observed IP | No route-specific size rule |

Counters are local to one Kong instance. Clients behind the same NAT may share a bucket. Untrusted X-Forwarded-For and X-Real-IP do not select a different bucket. The limits apply to request attempts and do not depend on authenticated user identity. A separate Nginx 256 KiB hard ceiling bounds buffering, and body reads have a five-second inactivity timeout. Sixty-four KiB accommodates the documented 100 items with bounded IDs and quantities. Middleware controls JSON syntax, media types and business validation. Kong 3.9.5's size plugin can respond 417 to an oversized request with `Expect: 100-continue`. Native HTTP errors raised before Kong processes a request can lack application correlation.

The stock correlation plugin generates or passes identifiers but does not implement the application contract for duplicate and ambiguous values. The global Pre-Function implements that small edge check. It preserves a single safe ID, generates a Kong request ID when absent, rejects malformed or ambiguous identifiers using a correlated RFC 9457 HTTP 400, and returns the same ID in response headers. Middleware still validates its own incoming headers and propagates the value to dependencies and events. Application problem responses retain their bodies, status and challenges. Kong-native 404, 413, 429, and proxy failures keep their native responses with a correlation header when Kong's request phases ran. These native errors do not promise an RFC 9457 body.

The gateway retains 1000 ms connect and 5000 ms read/write timeouts with zero automatic upstream retries. An upstream read timeout is an inactivity bound. An order POST with an uncertain outcome can be retried by the client using the original idempotency key. Access logging is disabled in Kong and application token validation errors use safe response details.

The Phase 10 overlay removes all host port mappings for CRM, Inventory, Billing, Middleware, PostgreSQL and RabbitMQ. Kong and Middleware share a dedicated network. Middleware retains Phase 9's internal business and identity connections. Keycloak remains on loopback for interactive token acquisition. Administration and diagnosis use trusted Docker access, such as Compose exec against the named project and internal authenticated application APIs. Operators should pass tokens over private input instead of putting them in shell arguments or logs. The standalone Phase 9 Compose files retain their separate loopback bindings. Direct Docker-network access and privileged workstation access remain trusted local boundaries. The deployment uses HTTP on loopback and private Docker networks.

### Assignment B results

- On the patched digest, the Assignment A order-to-invoice verifier passed. `verify-auth.py` checked successful authentication, missing, malformed, tampered, expired and wrong-audience tokens, insufficient permissions, cross-user HTTP 404 and user-header spoofing. The test used real signed Keycloak tokens and required the separate reader fixture. It checked the correlation header and body, Bearer challenges, stable idempotency after renewal and restoration of the interactive token lifetime.
- `verify-controls.py` checked valid and generated correlation values, invalid syntax, length and duplicate rejection, a correlated gateway 404, fixed-length and chunked 413, malformed JSON, invalid business input and HTTP 415. It confirmed the generated ID in both Middleware and Billing outbox events. In the rate check, changing the supplied forwarding address did not evade the POST quota. HTTP 429 included the correlation header and retry guidance. The isolated database had no idempotency row for the rejected submission, and the submission succeeded after the window.
- The controlled Middleware stop returned a correlated gateway failure. Pausing the upstream produced a correlated 504 at approximately the five-second read timeout, then live requests recovered. A temporary locally refused TCP target produced a correlated 502 and the restored route returned 200. Retrying the original idempotency key still resolved to a single persisted order. Tested bearer values did not appear in sampled Kong or Middleware logs.
- Runtime port inspection and host socket checks showed no application, database, or broker publications. Kong remained read-only and connected only to the gateway network. Middleware retained its gateway, business, and identity networks. Compose and Kong declarative parsing passed. The Java 21 JWT and correlation regression passed 16 tests with zero failures, errors or skips. No application sources, full-regression tests or Phase 9 image locks changed.
- Trivy reported **37 findings** on the patched Kong image, down from 44 using the same project vulnerability cache. The exact signed Ubuntu repository package revisions removed all seven listed util-linux package findings. The 31 remaining Medium and six Low findings have no listed fixes in the scan. No High, Critical or image secret findings were reported. Phase 9 findings remain recorded for Phase 12.
- The live snapshot recorded Kong at **72.04 MiB of 384 MiB**, Middleware at 243.5 MiB and Keycloak at 484.8 MiB. Host available RAM was 3.6 GiB with roughly 181 MiB of unused swap and 72 GiB of disk free. These are point-in-time values.

Run `python3 gateway/kong/verify-auth.py` and `python3 gateway/kong/verify-controls.py` after the existing verifier. Use the isolated project only. The controls verifier stops and pauses Middleware and temporarily recreates Kong with a closed-port fixture. It restores routing after the fixture. The authentication verifier temporarily updates the interactive client's token lifetime and restores its prior setting through the Keycloak Admin API. Keep the Phase 9 second-reader credentials private. The rate check waits up to about one minute for a reset. Stop both projects using the commands above to preserve the data volumes.

A temporary log-level override limited to the CRM and Inventory correlation filter recorded the same incoming correlation ID for a live gateway order in both downstream HTTP services. The filter logs contained no tested bearer value. The original log levels were restored. A valid inspector token passed via standard input to a privileged Docker exec also authenticated against the internal inspection endpoint. The interactive client returned to its original inherited lifetime, and fresh token issuance verified the effective five minutes.

## 10.11–10.12 release verification

### Fresh checkout and image reconstruction

Use Linux amd64 with Docker Compose supporting `!reset`, Java 21, Maven, Python with `cryptography`, and Trivy. Obtain the Phase 9 local image artifacts or reconstruct and scan them using the Phase 9 Dockerfiles before filling a **private override** with their local digests. Keep the checked-in Phase 9 lock as the record of the earlier verified images. The upstream image and security package sources require registry and Ubuntu repository access. An exact package disappearing from the signed repositories blocks this recipe until a replacement source or reviewed version is available.

For a fresh local environment, use `deployment/docker/generate-env.py` to generate the Phase 6 database environment, then `python3 messaging/rabbitmq/generate-local.py`, `python3 identity/keycloak/provision.py`, and `python3 identity/keycloak/prepare-apps.py`. Use the [Phase 9 verification record](phase-9-verification.md) for realm and locked service prerequisites. Preserve existing environments and volumes when the generators have already run. Set up a separate realm user with only `orders-read-own` and store its username and password in the Git-ignored `data/phase9-keycloak/phase9b-readonly-user.json` with mode 0600. The authentication verifier requires this fixture and a local bootstrap administrator.

If the Phase 9 artifacts are unavailable on the fresh workstation, build
`database/postgresql` as the local `connectbridge-phase6/postgres:18`
tag and `messaging/rabbitmq` as `connectbridge-phase8/rabbitmq:4.4.1`.
Start only the regression database and broker and run the full regression
procedure below to produce the four application JARs. After stopping those
dependencies, build `services/crm`, `services/inventory`, `services/billing`
and `services/middleware` one at a time with their Dockerfiles. Build the
identity image from `identity/keycloak`. Scan each rebuilt artifact before
using its inspected digest. Export the matching `CB_PHASE9_*_IMAGE`
variables and `CB_KEYCLOAK_IMAGE` from the private override. Shell
variables take precedence over the checked-in image lock during Compose
interpolation. Use the earlier startup commands with the inspected local
references and prepare the test identities before verification.

Build the gateway using the earlier Docker command and obtain its local manifest digest from `docker image inspect`. For a newly built artifact, export `CB_PHASE10_KONG_IMAGE` to the inspected local `connectbridge-phase10/kong@sha256:…` reference for Compose validation, startup, and verification. The default digest is an OCI manifest index available in the original workstation's local Docker store. Compose uses `pull_policy: never`. The name does not imply that the ConnectBridge image was published to a registry.

A no-cache reconstruction produced index `sha256:98a53d92f64429f928e8172c3ce3ceca16d01b8ee6f876af35d838fed482d4cc`. The artifact differs from the default lock. Its Kong release and the seven patched Ubuntu package revisions matched the pinned deployment, and its declarative parser accepted the same route configuration. This demonstrates reconstruction of the documented runtime and package inputs. The image bytes were not identical. Full integration and the release image scan use the default pinned image.

### Security review and fresh scan

The official Docker image is available, and Kong's 3.9.5 changelog records upstream Nginx security fixes. Neither registry availability nor an individual patch establishes ongoing OSS maintenance. The OSS repository's security policy describes vulnerability reporting and does not provide a 3.9 maintenance schedule. Kong's separate Enterprise policy dates 3.9 full support to 2025-12-12 and sunset support to 2026-12-12. An active OSS maintenance commitment for 3.9.5 could not be established. [Official image](https://hub.docker.com/_/kong/tags) · [OSS changelog](https://github.com/Kong/kong/blob/master/CHANGELOG.md#395) · [OSS security policy](https://github.com/Kong/kong/security/policy) · [Enterprise lifecycle](https://developer.konghq.com/gateway/version-support-policy/)

Trivy 0.76.2 refreshed its local vulnerability database. Metadata records an update at 2026-12-04 07:08:40 UTC and a download at 09:05:05 UTC. It scanned the default pinned local OCI index and reported **43 results** (37 Medium, six Low, zero High or Critical) and zero image secrets. Eight Medium package findings have listed fixes. These are four CVEs reported separately in `libssl3t64` and `openssl` (CVE-2026-107493, CVE-2026-107496, CVE-2026-121482, CVE-2026-84786), with Ubuntu revision `3.0.13-0ubuntu3.18` listed as fixed. The seven patched util-linux findings remain absent. The new findings supersede the preceding scan for the same image. The pinned artifact was retained for this verification assignment. Phase 9 findings remain unchanged.

The gateway is for local HTTP testing. The project assumes trust in privileged Docker users and the workstation. Rate limits use a single instance and the observed source IP, so NAT can combine unrelated client traffic into one bucket. Gateway-native error bodies differ from RFC 9457 and early network or parser failures may occur before a correlation ID can be attached. This configuration provides no production-readiness, high availability or distributed rate-limit assurance.

### Full regression procedure

Keep the gateway and identity stacks stopped during the Maven regression. Use the dedicated Phase 9B test database and broker with loopback ports for the host JVM. The Phase 10 deployment itself keeps these ports closed.

```bash
reg=(docker compose -p connectbridge-phase9b --env-file deployment/docker/.env.phase8 \
  -f deployment/docker/compose.yaml -f deployment/docker/compose.phase8.yaml)
"${reg[@]}" up -d --wait --no-build --pull never db
"${reg[@]}" up -d --wait --no-build --pull never rabbit
(
  set -a
  source deployment/docker/.env.phase8
  set +a
  JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 MAVEN_OPTS=-Xmx512m JAVA_TOOL_OPTIONS=-Xmx512m \
    mvn -B -o -f services/pom.xml clean verify
)
"${reg[@]}" stop db rabbit
```

Omit Maven's offline flag on a fresh checkout until Java and Maven dependencies are cached. A stopped or refused upstream can yield different native gateway status codes depending on cached resolution and socket state. The controlled closed-port fixture asserts 502 and the paused-service fixture asserts a bounded 504. If smoke verification is interrupted during a fixture, unpause Middleware if necessary, validate the unchanged declarative file, and recreate only Kong to restore normal routing. For an interrupted interactive expiry check, inspect the `cb-cli` lifetime in the local realm and restore its original inherited setting before rerunning verification. Use the documented local Docker-only administrative path with a valid inspector token supplied through private input.

### Local acceptance evidence

All three gateway scripts passed using the default pinned deployment. The lifecycle verifier rejected the inactive CRM customer and insufficient stock, then verified the Inventory unit price of USD 25.00 on a completed order. The successful path exercised the existing Camel orchestration, PostgreSQL persistence, RabbitMQ billing and invoice retrieval through the order API.

The authentication verifier passed all required token rejection cases, forged-header checks, cross-user denial, Bearer challenges and renewed-token idempotency. It independently checked the restored interactive token settings and issued a fresh token with the original lifetime. The controls verifier exhausted and recovered both the 20-request submission and 120-request retrieval quotas, checked both 413 body transports, and verified correlation in the two persisted outbox events. Rejected requests left no idempotency record.

Stopping and pausing Middleware produced controlled failures. The closed-port fixture produced a correlated 502, and the paused upstream produced a correlated 504 within the asserted 4.5–8 second interval. Kong was recreated from its unchanged normal configuration afterward. The original completed order remained accessible and the billing database contained exactly one invoice for it. Automatic gateway retries stayed disabled.

Docker runtime inspection confirmed UID/GID 1000, a read-only root, all capabilities dropped, no-new-privileges, one CPU, 384 MiB memory, 64 PID limit, healthy internal readiness, only the gateway bridge membership and only the loopback proxy port published. The Admin, Manager, cluster and TLS listeners tested closed. The application, database and broker had no host port bindings. Compose and Kong parsing passed.

The controlled full-stack snapshot measured Kong at 70.98 MiB (0.24% CPU), Middleware at 260.5 MiB and Keycloak at 522 MiB. The host had 3.4 GiB available RAM, 3.6 GiB of swap in use, about 435 MiB of unused swap and 72 GiB of free disk. The image build preceded gateway startup. The Maven run followed gateway shutdown and used a 512 MiB Java heap limit.

A temporary class-specific debug level confirmed that the same gateway correlation ID reached both the CRM and Inventory HTTP filters. The override was restored. An inspector token passed over standard input authenticated to the internal operations endpoint through Docker exec. After the token-expiry fixture, the realm verifier confirmed the existing subject IDs, signing key and five-minute token policy. The temporary refusal routing and paused Middleware state were restored.

### Release checkpoint

Phase 10.1–10.12 is accepted for local development. Phase 12 carries the 37 Medium and six Low Kong findings, including eight package findings with fixes for four OpenSSL CVEs. It also carries the OSS 3.9.5 maintenance uncertainty and the [Phase 9 residual findings](phase-9-verification.md). The locked OCI digest requires the local artifact or a verified replacement. Reconstruction produced a different digest and passed configuration parsing. The full integration suite covered the pinned artifact.

The release retains the local HTTP and privileged Docker trust assumptions, the single-instance IP rate limits and their NAT limitations, and the differences between native Kong errors and RFC 9457 responses. Phase 11 can use the verified route, health and network-isolation contracts as deployment inputs once authorized.

Java 21 `mvn clean verify` passed **93 tests with zero failures, errors or skips**. Surefire reported HTTP support 16, CRM 13, Inventory 13, Messaging support 10, Billing 6 and Middleware 35. The gateway, Keycloak and regression workloads were stopped afterward with their volumes preserved. No Phase 9 tracked files, image locks, or README were changed in this assignment. Python syntax, all seven files' whitespace checks and the final versionable-source Trivy secret scan passed with zero detected secrets. No files were staged.
