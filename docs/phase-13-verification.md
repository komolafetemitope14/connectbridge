# Phase 13 Assignment A verification

Assignment A adds centralized application logs to the existing single-node
Kind cluster. The released starting point was
`449d1848461dc2dd9e572402d39ff3804b655037` on `main`, with 18 Ready Pods,
five Helm releases and four Bound volume pairs. The observability namespace
already existed and had no workloads or persistent claims.

## Design and deployment

The separate `connectbridge-observability` release has one Loki, one Alloy
and one Grafana replica. The first Helm revision starts Loki, the second
starts Alloy and the third starts Grafana. This follows the data dependency
order and keeps the five business releases independent. The workloads
request 250m CPU and 448 MiB RAM in total and limit usage to 1,500m CPU
and 1,152 MiB RAM.

Loki uses a monolithic deployment, an in-memory ring with replication
factor one, TSDB v13 and filesystem storage. A 5 GiB claim holds chunks,
indexes, the write-ahead log and compactor state. The query lookback is
168 hours and the compactor enforces the same retention period. Loki's
manual log deletion API is disabled. Local-path request sizes do not
enforce host disk quotas. [Loki storage and retention](https://grafana.com/docs/loki/latest/operations/storage/retention/)

Alloy discovers only CRM, Inventory, Billing and Middleware containers in
`connectbridge-app`. It reads container logs through the Kubernetes API
using a one-hour projected service-account token and a Role scoped to that
namespace. A 256 MiB claim holds its read positions. The Loki index uses
`service_name`, `namespace` and `environment` labels. Correlation IDs and
other transaction fields remain in the JSON log line and can be queried
with LogQL. [Alloy Kubernetes log source](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.kubernetes/)

Grafana stores its SQLite database and local state on a 1 GiB claim. Its
datasource is provisioned from the chart and queries Loki server-side.
The generated admin password and encryption key are supplied from a
Kubernetes Secret. Anonymous access and self-registration are disabled.
Local access uses a port-forward bound to `127.0.0.1:3001`.
[Grafana datasource provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)

All three Pods run non-root with read-only roots, RuntimeDefault seccomp,
no privilege escalation, dropped capabilities and explicit resource limits.
The network policies isolate the namespace, allow DNS, allow Alloy's
HTTPS traffic to the API Service and backend addresses, and allow Alloy
and Grafana to reach Loki on TCP 3100. The API addresses are derived from
the live Service and EndpointSlice. Loki and Grafana have ClusterIP
Services. Alloy's health and debug HTTP port has no Service. Kubernetes
operators with port-forward, exec or node access retain privileged paths.
Loki's local HTTP access relies on the network boundary. Grafana applies
authentication to user-facing queries.

## Image and manifest security

The Linux amd64 Docker source, OCI platform manifest and CRI config
identities were verified locally for each image. The generic Kind import
requested foreign-platform descriptors that were absent from a
platform-filtered pull. The loader now has an explicit platform import
option. The successful import preserved the three selected platform
manifests and the existing image artifacts. [Observability image locks](../deployment/helm/connectbridge-observability/files/images.json)

| Image | Critical | High | Medium | Low | Unknown | Fix listed | Secrets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Loki 3.7.11 | 0 | 0 | 1 | 0 | 0 | 1 | 0 |
| Alloy 1.22.0 | 0 | 2 | 67 | 5 | 1 | 20 | 0 |
| Grafana 13.3.2 Ubuntu | 0 | 16 | 215 | 6 | 4 | 184 | 0 |
| **Total** | **0** | **18** | **283** | **11** | **5** | **205** | **0** |

The Grafana Ubuntu variant removed seven High Alpine OS rows and retained
16 High findings in embedded Go binaries and bundled plugins. The Ubuntu
variant has more Medium package findings. Alloy's two High rows are in
OpenTelemetry collector configuration dependencies. This deployment uses
the Loki log pipeline and limits network access. The embedded findings
remain visible, and no exception was added. Scanner-listed versions
require vendor integration and compatibility review. The raw reports
retain all package and advisory details. [Loki release](https://github.com/grafana/loki/releases/tag/v3.7.11) · [Alloy release](https://github.com/grafana/alloy/releases/tag/v1.22.0) · [Grafana release](https://github.com/grafana/grafana/releases/tag/v13.3.2)

Trivy 0.76.2 used the existing vulnerability database timestamped
December 7, 2026 at 13:03:22 UTC. It scanned OS and recognized library
packages and image filesystem and configuration secrets. Image coverage
depends on package metadata and built-in rules. The rendered Kubernetes
scan reported zero Critical or High findings, four Medium and two Low.
The Medium rows cover the three verified local registry aliases and
Alloy's scoped projected token. The Low rows cover Grafana's non-root
UID and GID 472. Helm strict lint, the strict server-side dry run for
21 public resources, Loki's native config validation and Alloy's native
config validation passed.

Assignment A is a single-node development deployment. Beyond-host
storage redundancy, backup restoration and long-running retention
expiry remain untested. The API collector adds control-plane traffic
and can lose in-flight batches or log lines removed by Kubernetes
rotation during an extended outage. Application metrics, comprehensive
dashboards, alerting and controlled incident detection are the later
Phase 13 assignments. [Deployment and operations](../observability/README.md)

## Milestone acceptance

| Milestone | Result |
| --- | --- |
| 13.1 Foundation and deployment | Verified the released starting state, exact three image locks, 21 public Helm resources and sequential startup in the existing namespace. |
| 13.2 Loki | Ready with a Bound 5 GiB claim. Pre-restart logs remained queryable after Loki restarted while Alloy was stopped. |
| 13.3 Alloy | Read only the four application container streams. App-scoped discovery and log reads succeeded. Cross-namespace Pod logs, cluster-wide discovery, Secret reads and exec were denied. The positions file persisted and new correlated logs arrived after restart. |
| 13.4 Grafana | Anonymous datasource requests returned HTTP 401. The provisioned datasource was healthy. Authenticated queries returned the correlated JSON logs for all four services, and Grafana's session survived its restart. |

The verification used read-only application requests that returned HTTP 401
with generated correlation IDs. It asserted the same IDs inside Loki
through Grafana, along with the three expected stream labels. The unrelated
network canary resolved the service names but could not connect to
Loki, Grafana or Alloy. The first verifier invocation put the
`--all-namespaces` flag before the kubectl subcommand. The corrected
invocation confirmed the denial without changing RBAC.

The cluster ended with one Ready node, **21 Running and Ready Pods**,
six deployed releases and seven Bound PVC/PV pairs. The observability
release is at revision 3. Its three claim UIDs and PV names matched
before and after the restart probes. The five business release revisions,
18 original Pod identities and restart counts, four original storage
pairs, eight order records, eight invoice records and 23 audit lines
matched the published Phase 12 checkpoint. The existing verifier
reconfirmed the eight business image locks and nine business workloads.
The temporary Job expired and no Jobs remained.

| Component | Measured working set | Measured CPU |
| --- | ---: | ---: |
| Loki | 58.2 MiB | 4.1m |
| Alloy | 36.9 MiB | 1.8m |
| Grafana | 234.1 MiB | 5.7m |
| **Total** | **329.2 MiB** | **11.6m** |

The table comes from a point-in-time CRI sample after the live regression.
Host available RAM was 5,592 MiB at entry and 6,396 MiB at the final
snapshot. Used swap peaked at 2,558 MiB in the sampled rollout checkpoints
and ended at 2,404 MiB. Free disk ended at 60 GiB. The final memory PSI
values were zero, the host OOM counter remained zero, and the node
reported no memory, disk or PID pressure.

Evidence is under `logs/phase13/assignment-a-20261208-121111-TWibv0/`.
It includes the image and manifest reports, initial and final snapshots,
the full live verification log and `assignment-a-acceptance.json`.
Assignment A passed operational verification. Final security acceptance is
pending. The initial image scans predated deployment and identified 18 High
rows on Grafana and Alloy. The Phase 12 gate covered the eight original image
locks. The extended gate now requires all three observability image reports
and the matching observability Helm render before an image promotion.

Grafana `13.4.0-ubuntu` passed an isolated SQLite migration and authenticated
Loki query rehearsal. The two residual Tempo rows are source-supported scanner
version-range dispositions. The exact revision recorded in the candidate's
bundled Tempo binary retains the 262,144-result cap and the SSE-C YAML redaction
change, including both vendor regression tests. No vendor attestation tying
these fixes to the candidate image digest was located. The policy gate binds
each observability disposition to its exact binary target, image digest,
dependency version, and advisory. [Tempo query limit fix](https://github.com/grafana/tempo/commit/650eb1985a0776789c8564122990f588a742356f)
· [Tempo SSE-C redaction fix](https://github.com/grafana/tempo/commit/bb8ca663db34a0980c9758b40d918fda3b4dbec3)

## December 9 checkpoint before authorization

The host journal records a system reboot beginning at 15:19:36 WAT on
December 8. Docker stopped at 15:19:49 WAT and the Kind control-plane
container started again at 15:20:30 WAT. That sequence accounts for the
cluster-wide container restarts. The journal does not identify who or what
requested the host reboot.

Read-only checks after the reboot matched the December 8 checkpoint for
all 21 Pod UIDs and container image IDs, six Helm releases, and seven Bound
PVC/PV pairs. All eight order records, eight invoices with one invoice per
order, and 23 audit entries matched. The check also verified CRM and
Inventory fixture records, 28 Keycloak user and client fingerprints, two
realm signing identities, and ten durable RabbitMQ quorum queues. The
expected three topic exchanges and ten bindings were present. No retained
OOM, pressure or eviction events were found for the node.

Authenticated Grafana 13.3.2 returned historical JSON logs written before
the reboot and newly correlated logs for CRM, Inventory, Billing and
Middleware. Alloy's positions file was present and nonempty. The control
verifier matched the running Alloy CRI configuration digest and the
reviewed log-only configuration, observed only TCP port 12345 listening,
and verified five NetworkPolicies and effective Alloy resource permissions
across all 11 live namespaces. Middleware could reach none of the three
observability components directly, and its service account lacked
administrative access. Grafana returned HTTP 401 to anonymous datasource
requests and used the provisioned Loki datasource.

The chart includes a file-provisioned **ConnectBridge application logs**
dashboard with a correlation-ID filter. The dashboard provider and
definition are mounted only in Grafana. Their checksum affects only the
Grafana Pod template. Live dashboard acceptance is part of the pending
rollout. [Operational verification commands](../observability/README.md)

| Outstanding finding | Reviewed disposition |
| --- | --- |
| Grafana `CVE-2026-21728` and `CVE-2026-28377` | Source-supported scanner version-range dispositions for the bundled Tempo binary at `v1.5.1-0.20260910130453-bcfe9f230c1d`. Digest-specific vendor attestation is unavailable. |
| Alloy `GHSA-vf52-ppm4-c35w` | Two genuine High findings in `usr/bin/alloy` for `configgrpc` `v1.70.0` and `confighttp` `v0.164.0`, scoped to the exact locked Alloy 1.22.0 image. No verified fixed Alloy release was identified in the December 9 upstream release check. |

The active policy at this checkpoint contains the five Phase 12 approvals.
The four observability dispositions, the Grafana memory request of 384 MiB
and limit of 512 MiB, and candidate promotion await explicit owner
authorization. The proposed review is December 10 at 12:00 WAT and the
proposed expiry is December 15 at 12:00 WAT. Any Alloy acceptance is local
only and must end early if a relevant control changes, its evidence becomes
invalid, or a verified fixed Alloy release becomes available. Renewal is
manual. The gate requires exact selectors, checks review and expiry
deadlines, and requires a live control record matching the assessed inputs
for approved observability dispositions. [Upstream advisory](https://github.com/advisories/GHSA-vf52-ppm4-c35w) · [Alloy releases](https://github.com/grafana/alloy/releases)

The December 8 isolated restore and migration added four successful SQLite
migrations with the original database record counts preserved. Its sampled
working set peaked at 348.7 MiB against a 384 MiB limit, leaving about
35 MiB of measured headroom. The stored pre-migration backup checksums
passed on December 9. A current, consistent backup and rollback readiness
check remain required immediately before cutover. Start the old Grafana
image against the restored pre-migration database if the candidate fails
after writing a migration. [Backup and rollback procedure](../observability/README.md#use-and-verify)

The resumed evidence is under `logs/phase13/assignment-a-resume-20261209/`.
All 31 gate regression tests, Helm strict lint and the Kubernetes strict
server-side dry run passed. The candidate-aware gate covered all 11 image
locks and returned exit 1 with zero evidence errors, zero Critical
vulnerabilities, zero detected secrets and four unapproved High findings.
Assignment A security acceptance and the final released-lock gate await
authorization and a verified rollout.

## December 9 authorization and cutover decision

The repository owner's authorization was recorded at **10:05:47 WAT on
December 9, 2026**. The policy validates nine exact entries. The five Phase
12 approvals match published HEAD. The two Grafana dispositions retain
their source-supported scanner classification. The two Alloy entries
accept only the specified local residual risks in the locked binary and
require the automated live control report. All four have a review deadline
of December 10 at 12:00 WAT and expiry of December 15 at 12:00 WAT. Alloy
acceptance ends early if a relevant control or the image changes, the
evidence becomes invalid, or a verified fixed Alloy release becomes
available. Renewal is manual.

The candidate values use the approved Grafana memory request of 384 MiB
and limit of 512 MiB. CPU, authentication and encryption settings match
the previous render. Helm strict lint and the server-side dry run passed
for 21 resources. The staged render matched the byte content of the
assessed render, with changes confined to the Grafana Deployment and
ConfigMap. The live control verifier passed on Grafana 13.3.2 and bound
its result to the refreshed Alloy scan and the final candidate render.

Trivy's refreshed vulnerability database was updated December 9 at
07:28:19 UTC. The run verified all 11 image locks and rescanned the locked
images and Java inventory. The candidate-aware gate returned **exit 1**
with **zero evidence errors, zero Critical vulnerabilities, zero detected
secrets and 21 unapproved High rows**. All 21 rows correspond to the newly
reported glibc advisory CVE-2026-136270. The four authorized observability
rows matched their approved scopes and did not block the gate.
[Ubuntu Security Notice USN-9730-1](https://ubuntu.com/security/notices/USN-9730-1)

| Affected lock | Blocking rows | Ubuntu fixed package release |
| --- | ---: | --- |
| Grafana candidate, Alloy, Kong | 2 per image | `2.39-0ubuntu8.13` |
| CRM, Inventory, Billing, Middleware | 3 per image | `2.39-0ubuntu8.13` |
| RabbitMQ | 3 | `2.43-2ubuntu2.8` |

Ubuntu identifies both package fixes. The scanned image digests still
contain the affected packages. A distribution package update does not
change an already published container digest. The Grafana candidate lock
remains staged. The existing observability release stays on revision 3
with Grafana 13.3.2 and its existing 160 MiB request and 384 MiB limit.

All 31 gate regression tests passed. The isolated December 8 migration
and backup evidence remain available. The new finding stopped the rollout
before the fresh pre-cutover backup, live migration, live dashboard check,
and final released-lock gate. Assignment A remains incomplete. Evidence
is under `logs/phase13/assignment-a-promotion-20261209/`, with the Trivy
assessment under `logs/phase12/assignment-c/phase13-a-20261209-vulnerability-refresh/`.

## Consolidated glibc remediation

The 21 blocking scanner rows mapped to one advisory, CVE-2026-136270.
Grafana, Alloy, Kong and the four Java services used Ubuntu Noble. Their
affected packages moved from `2.39-0ubuntu8.12` to `2.39-0ubuntu8.13`.
RabbitMQ used Ubuntu Resolute and moved from `2.43-2ubuntu2.7` to
`2.43-2ubuntu2.8`. All eight images updated `libc-bin` and `libc6`. The
four Java images also updated `locales`, and RabbitMQ updated
`libc-gconv-modules-extra`. [Ubuntu Security Notice USN-9730-1](https://ubuntu.com/security/notices/USN-9730-1)

The exact-version upstream Grafana, Alloy, Kong and RabbitMQ tags still
resolved to their original digests. The project rebuilt the eight image
variants from their exact amd64 bases, downloading one signed package set
per Ubuntu release. The builds reused the package files across siblings.
Keeping each original base preserves its application layers and upstream
layout. The package installer ran offline and retained the Docker image's
runtime settings. Package inventory checks confirmed that only the pinned
glibc packages changed. Trivy rescans of all eight candidates reported zero
rows for CVE-2026-136270 and zero secrets. No exception covers the glibc CVE.
[Reproducible candidate builder](../security/trivy/glibc.py)

The patched Grafana Tempo plugin and Alloy executable have the same SHA-256
hashes as their respective original binaries. The two Grafana and two Alloy
findings therefore remain on new digests. The replacement request retains
the exact package versions, binary targets and original review and expiry
deadlines. The existing policy approvals still refer to the original image
digests. The patched candidates remain staged until replacement approval
and a passing gate.

Candidate locks, vendor package checksums, build provenance, binary hashes,
and the replacement request are under
`logs/phase13/assignment-a-glibc-20261209/`. The released Helm locks retain
the current images. The candidate chart retains the authorized Grafana
384 MiB memory request and 512 MiB limit.

The eleven staged and retained locks passed local platform and CRI identity
verification. The five business profiles and observability chart passed
strict lint and the server accepted all 75 resources in strict dry run.
The existing isolated regression checks passed for RabbitMQ, Kong, and the
four Java images. Grafana reported version 13.4.0 and the patched Alloy
binary validated the log configuration. The live control verifier checked
the released Alloy image, verified its binary hash against the patched
candidate, and bound the result to the candidate scan and Helm render.
All 31 gate regression tests passed.

## Final authorization and promotion

The replacement authorization was recorded at **10:29:51 WAT on
December 9, 2026**. The four new digest-bound policy entries replaced the
four superseded entries. The five original Phase 12 entries are unchanged.
The affected Grafana Tempo and Alloy executable bytes match their prior
hashes. The two Grafana findings remain source-supported scanner
version-range dispositions without digest-specific vendor attestation.
The two Alloy findings remain genuine local residual risks. All four
dispositions retain the December 10 **12:00 WAT** review deadline and
December 15 **12:00 WAT** expiry. Alloy acceptance ends early if a control
or the image changes, evidence becomes invalid, or a verified fixed Alloy
release becomes available. Renewal is manual.

Both the candidate and released Trivy gates returned **exit 0** with full
coverage for 11 images, zero evidence errors, zero unapproved blocking
findings, zero Critical vulnerabilities, and zero detected secrets.
The vulnerability snapshot was updated December 9 at 07:28:19 UTC and
downloaded at 09:07:43 UTC. The Java index was updated December 8 at
00:58:21 UTC and downloaded at 10:52:15 UTC. Both met the existing
freshness policy. All scans reported zero instances of CVE-2026-136270
on the released locks. [Ubuntu Security Notice USN-9730-1](https://ubuntu.com/security/notices/USN-9730-1)

| Scanner severity | Refreshed vulnerable baseline | Patched candidate and release |
| --- | ---: | ---: |
| Critical | 0 | 0 |
| High | 27 | 6 |
| Medium | 568 | 463 |
| Low | 114 | 114 |
| Unknown | 146 | 146 |

The six remaining High vulnerability rows are the two original Keycloak
findings and the four authorized observability findings. Evidence records
the vulnerability and Java database file hashes and the raw Trivy reports.

RabbitMQ rolled out first, then the four Java services, Kong, and the
observability release. RabbitMQ, app, gateway, and observability advanced
to Helm revisions 5, 8, 3, and 4 respectively. Data and identity stayed at
revisions 1 and 5. All eight running CRI configuration identities matched
the verified lock records. Loki, PostgreSQL, Keycloak, and the system Pods
kept their prior identities and restart counts.

| Component | Released amd64 manifest SHA-256 |
| --- | --- |
| CRM | `5e91e95162fbbe37f1d86218ad025045b24b3cba3f541e25cd3b79a1b0567513` |
| Inventory | `2aeb9c7a3fb646297a6128275892f1ea485717adf67c014862f1b11fd3375054` |
| Billing | `5cae5d95a413f71502bcdb1b603c2343ca76e82958986619e85edfdc0b490309` |
| Middleware | `65828366846c2e424cfd63848adbfac4bb48403c4fb2105ff97115ddba4e8ff8` |
| RabbitMQ | `4ef0b3dd84b16278ac801fdaaff3a2a2445e715d14d2451b4f13f55c39ac3f4c` |
| Kong | `2237583e7ee7521eaf108554a571b73d615f823e3ffd3c987aad23936e0d0081` |
| Grafana | `92ac109314e0e3f707650d9b707c87f9f6232c5499c25e854444b34affeeb505` |
| Alloy | `6342e101fd1e6562edcc3753614e9518d0b0fe69bc7df843899bc74298f9cdc7` |

All **21 Pods** were Ready, all **six Helm releases** were deployed, and all
**seven PVC/PV pairs** matched their original IDs. All eight orders, eight
unique invoices, and 23 audit entries matched their original checksums.
Authenticated read-only probes through Kong, CRM, Inventory, and Billing
verified existing data and authorization boundaries. All 28 Keycloak
principal fingerprints and both public signing identities matched. The
ten RabbitMQ quorum queues, three exchanges, ten bindings, and active
manual-ack consumers passed continuity checks. The RabbitMQ cold archive
matched the mounted volume checksum, and all four PostgreSQL logical dumps
were readable by `pg_restore`.

Grafana moved from **13.3.2 to 13.4.0**. The protected SQLite backup opened
with its integrity intact, and the live Secret matched the recorded
encryption key. Post-cutover SQLite integrity passed and successful
migrations advanced from 728 to 732. The `connectbridge-application-logs`
dashboard persisted in Grafana's unified storage and its saved LogQL
query returned only the selected Middleware correlation ID. Grafana's
Loki-only datasource was healthy, and an anonymous datasource request
returned HTTP 401. Historical query checksums matched for all four
services, and fresh correlated logs arrived through Alloy. The original
Alloy PVC remained bound, and its persisted cursor file tracks the four
replacement application Pods. Five NetworkPolicies and effective RBAC
across 11 namespaces were reverified. [Grafana unified dashboard storage](https://grafana.com/whats-new/2026-04-14-unified-storage-for-folders-and-dashboards/)

Grafana used the authorized **384 MiB request** and **512 MiB limit**.
Its sampled working set ranged from **351.94 to 376.68 MiB**, leaving at
least **135.32 MiB** of sampled headroom. The eight replacement Pods had
zero restarts, the host OOM counter stayed at zero, and no temporary Jobs
remained. The old images and pre-cutover backups were retained. A rollback
after SQLite migration requires restoring the protected database with the
Grafana writer stopped before restarting the previous image. The rollout
did not need a live rollback.

All 31 security gate tests and the isolated candidate smoke tests passed.
The final released evidence and rollout checks are under
`logs/phase13/assignment-a-final-20261209/`. The protected backup files are
under `data/phase13-kind/assignment-a-final-20261209/`. Assignment A passed
acceptance. Assignment B awaits review.

# Phase 13 Assignment B verification

Prometheus lives in the restricted `connectbridge-metrics` namespace. It
scrapes itself over loopback. The application jobs scrape Spring Boot's
separate TCP 9091 management port at `/actuator/prometheus`. Middleware
also records Camel route outcomes and retries for the fixed CRM and
Inventory dependencies. Kong exposes request and latency metrics on TCP
8100, RabbitMQ exposes queue samples on TCP 15692 through `/metrics/detailed`,
and Keycloak exposes its existing management metrics on TCP 9000. The
RabbitMQ scrape requests queue depth and consumer counts for the
`/connectbridge` vhost. The broker's ten known queues include the retry
and dead-letter queues. Scrape labels use component, route and dependency
names. Business identifiers stay out of the metric labels.

Two exporters listen privately on TCP 9187. Each has its own Kubernetes
Secret and dedicated SCRAM PostgreSQL login. The login has `CONNECT` to
`postgres`, `pg_monitor`, a connection limit of three, a four-second
statement timeout and read-only transactions by default. Provisioning
checks that the login cannot connect to the business or identity databases
and lacks grants for creating objects. The local PostgreSQL instances use
SCRAM on the network with TLS disabled. Namespace and Pod selectors allow
each exporter to reach its own database only on TCP 5432.

ClusterIP Services and default-deny NetworkPolicies keep management
ports within the cluster. The metrics chart allows only the Prometheus
Pod to scrape the target ports. Use a Kubernetes operator port-forward
bound to `127.0.0.1:19090` for private Prometheus queries. Grafana still
has its authenticated Loki datasource. The Prometheus datasource,
Grafana-to-Prometheus access and Grafana metrics dashboard acceptance are
deferred by explicit owner instruction.

The scrape interval is 30 seconds and the timeout is five seconds. The
external scrape jobs cap samples at 5,000 per scrape. Prometheus requests
75m CPU and 96 MiB RAM and limits usage to 400m CPU and 384 MiB RAM. Each
exporter requests 15m CPU and 24 MiB RAM and limits usage to 150m CPU and
96 MiB RAM. Prometheus uses 48-hour and 1 GiB TSDB retention and a 2 GiB
persistent claim. Kind's local-path provisioner does not impose a host
filesystem quota for this claim.

## Security assessment and predeployment

The gate requires all 13 image reports in both candidate and released modes.
The two metrics reports must share an assessment directory with the scanned
Helm manifest, OCI filesystem inventory, execution status and database
metadata. The gate checks SHA-256 associations against the exact local
image locks, rendered workloads and original patched binary provenance.
The filesystem scanner hashes packaged layers and verifies the complete Go
executable inventory. It preserves the OS package inventory check for
business and log images. [Metrics build and packaging](../security/trivy/candidates/metrics/README.md)

Trivy detected no vulnerabilities or secrets in either scratch image. It
enumerated 242 package occurrences for Prometheus, 199 for promtool and
34 for PostgreSQL Exporter. The metrics Helm scan reported three Medium
KSV-0125 findings for the local registry aliases, one for each Deployment.
The gate checks the aliases against the matching immutable source and
platform identity. No exception or expiry was added. The complete
prepromotion check passed with six historically approved High vulnerability
rows and three historically approved High infrastructure rows. The
mandatory Loki-only control evidence was refreshed against an observability
render that matched the existing live release.

On December 9 the project kubeconfig selected `kind-connectbridge`.
The host journal recorded a reboot at 14:24 WAT after Docker stopped at
14:24:07 and before the Kind container rejoined the bridge at 14:24:46.
The business and system Pod containers started again from 14:24:50.
The journal does not identify the requester of the reboot. The predeployment
baseline matched all 21 Ready Pods, seven persistent volume pairs, eight
orders and invoice groups and 23 audit entries. The PostgreSQL backup
verification read five custom-format archives with `pg_restore`. The
existing RabbitMQ archive passed checksum verification. Authentication,
RabbitMQ durable topology and consumer checks, historical log queries
and the Grafana dashboard passed before promotion.

Java 21 passed 94 tests. The Middleware integration suite submitted an
order through Camel with a controlled dependency retry, scraped actual
HTTP, route and retry metrics on the management port and confirmed the
business listener returned HTTP 401 for the scrape path. All 65 security
regression tests passed. The five business and existing observability
renders passed strict server-side Kubernetes validation. The metrics
chart passed strict lint, validation of 29 resources against Kubernetes
and a config check by the locked promtool binary.

## Rollback boundary

Use the project kubeconfig and `kind-connectbridge` context. The
pre-change Helm revisions are application 8, gateway 3, messaging 5,
identity 5, data 1 and observability 4. Use `helm rollback` for the
affected application, gateway or messaging release and verify the
original image and storage identities before serving the test traffic.
Rollback images were verified locally. Keep the Prometheus claim and
the original seven volume pairs. The metrics workloads can be stopped
independently by scaling the three metrics Deployments to zero. The
existing database, broker and Grafana releases have their own recovery
procedures. Protected archives are under
`data/phase13-kind/assignment-b-20261209/backup-155320/`.

## Operational acceptance evidence

The staged rollout advanced RabbitMQ to revision 6, Kong to revision 4
and the applications to revision 9, then installed the dedicated metrics
release at revision 1. Identity remains at revision 5, data at revision 1
and observability at revision 4. All seven live Helm manifests matched
their assessed renders. All 15 platform workloads used their expected CRI
config digest from 13 distinct Linux amd64 image locks. The business and
metrics chart locks were then promoted locally.

| Scrape job | Active series | Sample verification |
| --- | ---: | --- |
| Prometheus | 1,138 | Readiness, health, build information and TSDB head series |
| CRM | 350 | JVM, HTTP requests and latency histogram |
| Inventory | 382 | JVM, HTTP requests and latency histogram |
| Billing | 380 | JVM, HTTP requests and latency histogram |
| Middleware | 978 | HTTP and JVM, Camel route timers and exchange outcomes, dependency retries |
| Kong | 154 | HTTP request counts and request latency |
| RabbitMQ | 71 | Per-queue ready-message counts and consumer counts |
| Keycloak | 1,040 | JVM memory samples |
| Business PostgreSQL | 737 | `pg_up = 1` and PostgreSQL database statistics |
| Identity PostgreSQL | 589 | `pg_up = 1` and PostgreSQL database statistics |
| **Total** | **5,819** | **Ten healthy scrape jobs** |

The unauthorized network canary resolved all ten private Services and
could connect to none of them. It expired and left no Job. The public
Kong proxy returned HTTP 404 for `/metrics`. The Grafana control
verifier reconfirmed the sole Loki datasource, anonymous HTTP 401,
unchanged network controls and scoped Alloy RBAC. Both historical and new
correlated logs were queryable, and the log dashboard passed.

A controlled Prometheus restart changed its Pod UID while the 2 GiB
claim and volume kept their original UIDs. A sample scraped at
16:20:02 WAT remained queryable. Prometheus reported effective retention
of two days or 1 GiB. No business identifier labels were detected. The
first verifier run reached the restart check but its separate network
canary expired before the final endpoint. The revised bounded Job checked
every endpoint and expired. Historical sample and event evidence were
captured from the completed restart.

The end-to-end business check reached `COMPLETED` through Kong and
RabbitMQ, preserved idempotency and persisted one invoice. All eight
original orders and invoices remained, making nine orders and nine
invoice groups in total. The original 23 audit lines remained as the
prefix of the final 25. Ten durable quorum queues, three topic exchanges,
ten bindings and manual-ack consumers passed. Final state was 24 Ready
Pods and eight Bound volume pairs. The six planned application and
infrastructure replacements and three metrics Pods had zero container
restarts. The node had zero OOM kills or pressure events.

The CRI sample recorded 46.06 MiB for Prometheus, 9.00 MiB for the
business exporter and 7.70 MiB for the identity exporter. Together they
used 62.76 MiB of working memory and about 2m CPU. At the final workload
snapshot the host had 5,877 MiB of available RAM, 945 MiB of swap in use
and 38 GiB of free disk. Long-running retention expiry, restore from
these archives, and repeatable signed rebuilds remain open. The local
single-node release provides no high-availability guarantee.

The exact 13-image inventory, metric samples, rollback image checks,
prepromotion gate, and released-lock gate are recorded under
`logs/phase13/assignment-b-20261209/resume-155320/`. The checksummed
metrics evidence bundle is in `resume-155320-metrics-bound/` beside it.
The project owner formally accepted Assignment B on December 9, 2026,
under the Loki-only Grafana scope. Grafana Prometheus datasource,
network access and metrics dashboard checks remain deferred. The owner
authorized the simplified Assignment C local implementation and rollout.

# Phase 13 Assignment C verification

The project owner formally accepted Assignment C and closed Phase 13 on
December 9, 2026, under the simplified native alerting and Loki-only
Grafana scope. Local implementation stands at 77.78% (Phases 0–13).
The published implementation stands at 72.22% (Phases 0–12), through
`449d1848461dc2dd9e572402d39ff3804b655037`. Repository publication
awaits separate owner authorization.

The reports and protected runtime artifacts under `logs/` and `data/`
are local evidence excluded from Git. The repository keeps release locks,
recipes, build provenance, verification procedures and summarized results.

The existing Prometheus release evaluates the `connectbridge-operations`
group every 30 seconds. Its ConfigMap supplies the scrape configuration and
rules through a read-only mount. A checksum of both files drives a normal
Helm rollout. The security gate binds the assessed file, loaded path,
volume, Prometheus flags and checksum to the version-controlled rule
source. The release uses the same metrics images, storage and resources.
Prometheus evaluates alert state locally. Alertmanager and external
notification delivery are outside the simplified scope. Grafana retains
the authenticated Loki datasource. Its Prometheus datasource, network
access and metrics dashboards remain deferred.

| Alert | Local threshold | Hold | Severity |
| --- | --- | ---: | --- |
| ScrapeTargetUnavailable | Required `up = 0` or the required job series is absent | 1m | Critical |
| ApplicationHighServerErrorRate | More than 5% HTTP 5xx across at least 20 requests in 5m, per app | 3m | Warning |
| ApplicationHighLatency | HTTP histogram p95 above 1 second across at least 20 requests in 5m, per app | 3m | Warning |
| CamelRouteFailures | At least five additional failed exchanges in 5m, per named order route | 2m | Warning |
| MiddlewareDependencyRetries | At least five additional retry attempts in 5m, per CRM or Inventory dependency | 2m | Warning |
| RabbitMQBusinessQueueBacklog | More than 20 ready messages or zero consumers in either primary billing queue | 3m | Warning |
| RabbitMQDeadLetterMessages | At least one ready message in either billing dead-letter queue | 2m | Warning |
| PostgreSQLExporterConnectivity | A reachable exporter has `pg_up = 0` or no `pg_up` series | 1m | Critical |
| PrometheusResidentMemoryHigh | Prometheus process RSS above 300 MiB | 5m | Warning |

One minute allows two scrape periods before a critical alert fires. The
20-request floor filters the effect of isolated slow or failed requests
on a quiet workstation. The HTTP alerts exclude management traffic, and
the error numerator includes only 5xx responses. Five events and a
two-minute hold distinguish repeated integration issues from isolated
retries or business rejections. Both primary queues had zero backlog
and two consumers during baseline verification. The retry queues can
remain inactive. The separate dead-letter alert gives an operator time
to inspect accumulating failures without injecting live failed messages.
The memory threshold leaves margin below the existing 384 MiB limit.
These are initial local operational thresholds. Production SLOs and
long-duration workload behavior need separate validation.

[Rule source](../deployment/helm/connectbridge-metrics/files/alerts.yaml) ·
[Promtool scenarios](../observability/alert-rules.test.yaml) ·
[Operator runbooks](observability-runbooks.md)

## Rule verification and live exercise

The locked Prometheus image's promtool validated the rendered
configuration and all nine rules. Nine synthetic scenarios passed 37
assertions for healthy inputs, pending and firing alerts, resolution,
missing series, counter resets, low HTTP volume, inactive retry queues,
and separate business and identity PostgreSQL connectivity failures.
These scenarios exercise evaluation semantics. The live exercise supplied
the operational firing and recovery evidence.

Strict Helm lint and Kubernetes server-side dry run passed for 29 metrics
resources. The prepromotion gate passed with all 13 images. Helm upgraded
only `connectbridge-metrics`, from revision 1 to revision 2, and the live
Helm manifest matched all 29 assessed resources. Before the exercise,
nine rules evaluated successfully and all ten scrape jobs were healthy.
The exercise temporarily scaled `postgresql-exporter` to zero. It left
the business PostgreSQL database running and restored the exporter to one
replica automatically.

| December 9 WAT | Event |
| --- | --- |
| 16:39:08.525 | Exercise started with a healthy exporter and zero active alerts |
| 16:39:11.618 | Failed scrape observed |
| 16:39:35.780 | `ScrapeTargetUnavailable{job="postgresql"}` pending |
| 16:40:36.196 | Alert firing with the other nine jobs healthy |
| 16:40:36.435 | Exporter replica count restored |
| 16:40:42.106 | All scrapes healthy and both exporters reporting `pg_up = 1` |
| 16:41:06.192 | Alert resolved |
| 16:41:06.347 | Original exporter specification and metrics Helm revision verified |

Scrape failure was observed after 3.093 seconds, pending after
27.254 seconds and firing after 87.671 seconds. From replica restoration,
the scrape and database signals recovered in 5.671 seconds and the alert
cleared in 29.758 seconds. The end-to-end incident lasted 117.667 seconds.
These are observed local timings at the current scrape and evaluation
intervals. The measurements do not represent external notification delivery.

## Rollback and remaining limits

The pre-change metrics Helm revision is 1. Confirm the project context
and the claim identity before a rollback to that revision. This rollback
restores the Assignment B scrape-only configuration and preserves the
Prometheus volume.

```bash
helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge \
  --namespace connectbridge-metrics rollback connectbridge-metrics 1 --wait --timeout 150s
```

The local single-node deployment has no high availability. Prometheus
must be running to evaluate rules. Existing telemetry lacks PVC
free-byte alerts and independent off-host availability checks.
Long-duration retention expiry and full backup restoration remain
unverified. The earlier backup checks established archive readability.
Signed clean-room rebuilds remain outside this verification scope.
External notification delivery and the Grafana metrics dashboards remain
deferred. The alert thresholds have no production SLO validation.

## Final local acceptance evidence

Final checks found nine healthy rules and zero active alerts. All ten
intended jobs were up and both exporters returned `pg_up = 1`. The
unrelated network canary resolved ten private Services and was denied
access to all ten. Kong returned HTTP 404 for `/metrics`. No temporary
Jobs or project port-forwards remained. The final live 13-image inventory
matched the previously accepted locks across 15 workloads.

Twenty-four Pods were Ready and all eight PVC/PV identities matched the
baseline. Only the expected Prometheus and business exporter Pods were
replaced. Prometheus still returned the historical Assignment B sample.
The nine orders, nine single-invoice groups and 25 audit entries were
preserved exactly. Read-only business and role checks passed without
creating an order. The broker retained ten durable quorum queues, three
topic exchanges, ten bindings and active manual-ack consumers. Grafana
reconfirmed its sole Loki datasource, anonymous access denial,
historical and newly correlated logs, and the existing log dashboard.
Alloy retained application-scoped discovery and log permissions.

Final cardinality was 5,926 active series, compared with 5,773 before
this rollout and 5,819 at Assignment B acceptance. Prometheus used
56.51 MiB of memory and 4.59m CPU. The business exporter used 7.95 MiB
and 0.00m CPU at sampling resolution, while the identity exporter used
8.49 MiB and 0.34m CPU. The combined 72.95 MiB and 4.93m CPU compare
with 62.76 MiB and 1.98m CPU at the Assignment B snapshot. These are
point-in-time samples. The host had 6,158 MiB RAM available, 1,057 MiB
swap in use, 38 GiB disk free, zero recent full memory pressure and no
new OOM kills.

The security suite passed 66 tests, including six distinct ways to
alter the alert wiring while refreshing the outer evidence checksums.
The Java applications, dependencies and runtime settings remained at the
Assignment B baseline, whose 94 Java 21 tests are historical evidence.
Both gates evaluate the unchanged 13 images and the fresh Assignment C
source and metrics configuration assessments. The retained image
evidence reports zero vulnerabilities and secrets for both metrics
images. The metrics Helm assessment retains three Medium local-registry
findings. The complete assessment reports 6 High, 463 Medium, 114 Low
and 146 Unknown vulnerability rows, plus 3 High, 42 Medium and 49 Low
configuration findings. Existing approvals cover the High rows and
their original deadlines still apply. The released-lock gate result,
incident timeline, native tests, runtime checks and resource snapshots
are saved under `logs/phase13/assignment-c-20261209-163031/`.
