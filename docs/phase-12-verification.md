# ConnectBridge Phase 12 verification

## Assignment A scope

Milestones 12.1–12.4 establish a local Trivy baseline for the released checkout
`b908300957ebc83582723ba097aa68a96a63d273` on `main`. The working tree was
clean at entry and the checked-out commit matched the local `origin/main`
tracking ref. The assessment inspected the shipped application and public
configuration. Phase 12 remains open for Assignment B.

| Milestone | Acceptance evidence |
| --- | --- |
| 12.1 Security inventory and scanner baseline | Repository and runtime inventory, release and storage snapshots, cache inspection and two successful database refreshes |
| 12.2 Container image vulnerabilities | Eight Docker-only vulnerability and secret scans against the verified Linux amd64 locks, with comparisons to Phases 6–11 |
| 12.3 Java dependency and artifact vulnerabilities | Java 21 effective POM, seven Trivy POM targets, six built-JAR scans, nested runtime inventory and recorded Maven test-classpath scan |
| 12.4 Secrets and misconfiguration | Source controls, Dockerfile and Terraform results, all five Helm profiles, Kubernetes resources and native Compose and Ansible checks |

### Inventory and coverage

| Material | Assessment mechanism |
| --- | --- |
| Eight deployed application and infrastructure images | Existing Docker, containerd and CRI lock verifier; running Pod ancestry; Trivy OS and supported language packages, filesystem secrets and image configuration secrets |
| Chart lock, Phase 9 image pins, Phase 10 Kong pin, Dockerfiles and prior build evidence | Exact digest correlation, signed upstream package revision review and Trivy Dockerfile checks |
| Parent and six Maven modules, resolved runtime and test dependencies | Maven effective POM, Trivy POM analysis, built JAR inventory, recorded Surefire classpath and matching Maven-cache JARs |
| Four executable Boot JARs and two shared-library JARs | Per-artifact SHA-256 and Trivy archive analysis with comparison against `BOOT-INF/lib` entries |
| Tracked Java, SQL, templates, configuration, scripts, metadata and Markdown | Git allowlist, Trivy built-in secret rules and independent per-file positive controls |
| Five Compose files and their combinations | Trivy format discovery probe; native Compose normalization using synthetic inputs and selected security fields |
| Helm chart and values, five profile renders | Strict Helm lint, templates rendered for Kubernetes 1.37.0, Trivy Kubernetes checks and the existing cross-profile verifier |
| Kind manifests, runtime policies and storage | Trivy for Kubernetes API manifests, local review of Kind configuration and live read-only metadata checks |
| Terraform source and provider lock | Trivy root module scan and Terraform provider-schema validation |
| Ansible playbooks, inventory, roles and configuration | Trivy experimental Ansible coverage probe; native syntax checks and targeted privilege and file-mode review |

The unit and integration regression result of 93 passing tests and six
completed orders with six uniquely persisted invoices comes from Phase 11.
Assignment A reused those Java build artifacts and read-only deployment checks.
The assessment did not run an order transaction, rebuild images, change
dependencies or rerun the application test suite. [Phase 11 evidence](phase-11-verification.md)

## Environment and scanner databases

The Lenovo T480 reported eight logical CPUs, 15,233 MiB of RAM and 4,095 MiB
of swap. The assessment used Java 21.0.13.1, Maven 3.9.12, Trivy 0.76.2,
Kubernetes 1.37.0 and Helm 4.3.2. Kubernetes API commands explicitly selected
`data/runtime/config/kubeconfig.yaml` and `kind-connectbridge`.

| Database | Schema | Previous data timestamp (UTC) | Refreshed data timestamp (UTC) | Advertised next update (UTC) |
| --- | ---: | --- | --- | --- |
| Vulnerability | 2 | Dec 4 07:08:40 | Dec 5 07:03:35 | Dec 6 07:03:35 |
| Java artifact index | 1 | Dec 2 01:00:23 | Dec 5 00:59:54 | Dec 8 00:59:54 |

Both prior timestamps were past their advertised next update. The initial
sandboxed registry attempt failed at DNS socket creation. The approved
retry refreshed the vulnerability DB at 10:38:38 UTC and the Java DB at
10:42:14 UTC through Trivy's registry mirror. The cache remained approximately
3.3 GiB at `logs/trivy-cache`. Image and Java scans used the refreshed cache
offline with downloads disabled during the scans. Secret-only scans did not
consult the vulnerability databases. Trivy's IaC reports used the embedded
checks because the project had no downloaded checks bundle.

## Locked image vulnerabilities

All eight Docker references resolved to their locked Linux amd64 manifests.
The Kind images' containerd target indexes and running Pod CRI config
digests agreed with the earlier deployment. The two PostgreSQL workloads
use one image. Every Trivy report matched its exact Docker source digest.
The chart lock records the full source references and platform manifests.
The runtime lock evidence includes every full index, platform and config
digest. [Chart image lock](../deployment/helm/connectbridge/files/images.json)

| Image version | Exact Docker source reference | Platform manifest prefix | CRI config prefix |
| --- | --- | --- | --- |
| PostgreSQL 18.7 | `connectbridge-phase6/postgres@sha256:6aad1e9a520924daa1ec3443305a9e7b8b5f5bfd9c9360df0e392a47b5725c79` | `488fa9eb8fd9` | `60f90283ce91` |
| RabbitMQ 4.4.1 | `connectbridge-phase8/rabbitmq@sha256:fe62b7eef52163625c6aa949f901b26a556821532673f267113817d0f6bd78b4` | `e8dbc7e7da2d` | `b3159a78d446` |
| Keycloak 26.8.2 | `connectbridge-phase9/keycloak@sha256:32ffe12ad061abec8352db15ae0f15b8d5b955319c103dcacc30b84344683e2f` | `c1d7df0a0940` | `46d4a680ea76` |
| CRM 0.1.0-SNAPSHOT | `connectbridge-phase9/crm@sha256:2e3be84e583693cf4d90507c8a54f5ef050a3fc909e602a81da1d305ddc5a2de` | `de9745caf862` | `2bffc3885c2d` |
| Inventory 0.1.0-SNAPSHOT | `connectbridge-phase9/inventory@sha256:d9884e1342090dd3771d7e7fe3d2e8fe14bf4eb0b3a193dc6ab2a4c8d0903db2` | `93d21f3eed0e` | `fdab73fc3e1a` |
| Billing 0.1.0-SNAPSHOT | `connectbridge-phase9/billing@sha256:47c8830417aa7cde64151212c8e2c03ff24bf964e70368130d1750bca1f5401f` | `b6e4f376e415` | `38fd4c7ecefb` |
| Middleware 0.1.0-SNAPSHOT | `connectbridge-phase9/middleware@sha256:1dc31286f568bf2c0fbe59acf9f4224d52a73a5f76e02d2d2690cdca3d717de8` | `d3904e168036` | `3ccd3d4cfa7f` |
| Kong OSS 3.9.5 | `connectbridge-phase10/kong@sha256:c92cf7dd9edaad6b9d1568b129aa7f9d2e89ce9f789c4a8b0c5980ef6a30b1cd` | `357b77c2bd07` | `bc8df0ae332e` |

| Image | Ecosystem and package records | Critical | High | Medium | Low | Unknown | Fix listed | No fix listed | Secrets |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| postgresql | alpine 3.24.4 (53 alpine) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rabbitmq | ubuntu 26.04 (92 ubuntu) | 0 | 0 | 100 | 5 | 0 | 48 | 57 | 0 |
| keycloak | redhat 9.9 (44 redhat + 515 jar) | 0 | 2 | 30 | 33 | 0 | 6 | 59 | 0 |
| crm | ubuntu 24.04 (136 ubuntu + 73 jar) | 0 | 0 | 62 | 15 | 0 | 8 | 69 | 0 |
| inventory | ubuntu 24.04 (136 ubuntu + 73 jar) | 0 | 0 | 62 | 15 | 0 | 8 | 69 | 0 |
| billing | ubuntu 24.04 (136 ubuntu + 92 jar) | 0 | 0 | 62 | 15 | 0 | 8 | 69 | 0 |
| middleware | ubuntu 24.04 (136 ubuntu + 117 jar) | 0 | 0 | 62 | 15 | 0 | 8 | 69 | 0 |
| kong | ubuntu 24.04 (122 ubuntu) | 0 | 0 | 55 | 6 | 0 | 8 | 53 | 0 |
| **Total** | | 0 | 2 | 433 | 104 | 0 | 94 | 445 | 0 |

The 539 findings are package/advisory rows across images. Shared base layers
and CVEs present in several packages are counted in each applicable row.
A listed fix is Trivy metadata and still needs vendor and packaging review.
PostgreSQL's APK inventory does not identify the upstream server build as a
separate package. RabbitMQ's scan did not identify broker or Erlang packages.
Kong appears as an Ubuntu package with no separate Lua/OpenResty library
inventory. The application JRE comes from its Temurin base and is not a JVM
package in the Ubuntu inventory. Track these vendor artifacts against their
own advisories. Java archives were detected in Keycloak and all four business
images. Package and secret detection are limited by supported ecosystems,
available metadata, files inspected and built-in rule coverage.

### Comparison with prior evidence

The comparison matches image digest, CVE, package name, installed version
and scanner ecosystem. Phase 11 carried the findings forward without
rebuilding the locked artifacts. The unchanged package versions and target
inventories make the additions consistent with updated advisory intelligence.
The wider secret scan now includes image configuration. No historical finding
disappeared from the comparable locked-image reports.

| Image | Comparable historical result | Current change |
| --- | --- | --- |
| PostgreSQL | Phase 9, 0 | Still 0 in the supported APK inventory |
| RabbitMQ | Phase 9, 84 with 16 fixes listed | 105 with 48 fixes listed. Twenty-one new package rows, including six GCC-family advisories and three OpenSSL rows. Twenty-nine existing rows gained a listed fix |
| Keycloak | Phase 9, 62 with 2 High and 6 fixes listed | 65 with 2 High and 6 fixes listed. Three glibc rows report CVE-2026-121758 |
| CRM, Inventory, Billing and Middleware | Phase 9, 53 per image with 0 fixes listed | 77 per image with 8 fixes listed. Each gained 18 GCC-family and six OpenSSL rows, and two existing OpenSSL rows gained fixes |
| Kong | Phase 10, 43 with 8 fixes listed | 61 with 8 fixes listed. Eighteen GCC-family rows were added and all eight OpenSSL rows remained |

- **Keycloak.** Guava CVE-2026-102554 remains High in Trivy on
  `33.6.0-jre`. The scanner names an Android fix. Guava's release notes
  confirm the parallel `33.7.2-jre` fix. Track a vendor image carrying the
  fixed server dependency. The documented local flows did not use the
  affected native deserialization path. OpenJDK CVE-2026-91403 remains High
  with no fixed RPM listed for `1:21.0.13.1.2-1.2.el9`. The other five
  fix-listed rows are four MariaDB driver findings and one OpenTelemetry
  finding. The assessed deployment uses PostgreSQL and has tracing disabled
  according to Phase 9. The three previously High SQLite findings were
  addressed in Phase 9 by a signed Red Hat SQLite RPM. [Phase 9 verification](phase-9-verification.md) · [Guava 33.7.2 release](https://github.com/google/guava/releases/tag/v33.7.2) · [Red Hat OpenJDK advisory](https://access.redhat.com/security/cve/cve-2026-91403)
- **RabbitMQ.** The 48 Medium rows with fixes comprise 27 OpenSSL rows
  (nine advisories across three packages, fix `3.5.5-1ubuntu3.8`),
  16 util-linux rows (two advisories across eight packages, fix
  `2.41.3-3ubuntu2.4`) and five perl-base rows (fix `5.40.1-7ubuntu0.5`).
  Phase 8 separately removed the unused Pebble binary after reviewing its
  fixable Go finding. That remediation predates this assessment.
  [Phase 8 verification](phase-8-verification.md) · [Phase 9 verification](phase-9-verification.md)
- **Kong and Java application bases.** CVE-2026-107493, CVE-2026-107496,
  CVE-2026-121482 and CVE-2026-84786 affect both `libssl3t64` and `openssl`
  at `3.0.13-0ubuntu3.17`. Trivy lists `3.0.13-0ubuntu3.18` as fixed.
  Prior signed util-linux revisions removed the seven Kong rows in Phase 10.
  Phase 9 separately installed signed SQLite and util-linux revisions in
  all four Java bases, dropping their counts from 70 to 53. Those are
  documented package changes. Assignment A leaves the new and remaining
  findings open. [Phase 9 verification](phase-9-verification.md) · [Phase 10 verification](phase-10-verification.md)
- **Kong lifecycle.** The OSS 3.9.5 release includes published security
  fixes. Kong's published Enterprise full-support end is 2025-12-12 and
  sunset end is 2026-12-12, with no patches during sunset. An ongoing OSS
  3.9 maintenance commitment remains unverified. [Kong OSS release](https://github.com/Kong/kong/releases/tag/3.9.5) · [Kong OSS security policy](https://github.com/Kong/kong/security/policy) · [Enterprise lifecycle](https://developer.konghq.com/gateway/version-support-policy/)
- **Portability.** The OCI indexes are local Linux amd64 build artifacts.
  The Kubernetes tags resolve through the local content store. Matching a
  build recipe or image name establishes neither byte identity nor
  registry availability. Phase 10's reconstruction produced a different
  digest. Preserve the original OCI content and attestations or review a
  separately verified replacement and rerun the scans before changing a
  lock. [Phase 10 verification](phase-10-verification.md) · [Phase 11 verification](phase-11-verification.md)

## Java dependencies and artifacts

The effective reactor model resolved Spring Boot 4.1.3 and, for middleware,
the Camel 4.22.3 BOM. Boot manages Spring Framework and Security, Hibernate
Validator, Jackson, Flyway, PostgreSQL JDBC and test dependencies. HTTP
support contributes MVC and OAuth2 Resource Server. Messaging support
contributes AMQP, Spring JDBC and Jackson. Billing and middleware include
messaging support. All four application modules package HTTP support.

| Module | Trivy POM records | Nested runtime JARs matched | Trivy archive package records | Recorded test-classpath JARs |
| --- | ---: | ---: | ---: | ---: |
| Parent | 411 | — | — | — |
| HTTP support | 53 | 0 (thin) | 1 | 81 |
| Messaging support | 46 | 0 (thin) | 1 | 74 |
| CRM | 71 | 70/70 | 73 | 111 |
| Inventory | 71 | 70/70 | 73 | 111 |
| Billing | 72 | 87/87 | 92 | 129 |
| Middleware | 97 | 112/112 | 117 | 152 |

The parent POM includes managed-version records. Parent and module counts
overlap and are not a denominator for shipped libraries. The application
POM analyses missed nested dependencies contributed by local shared modules
and the Boot JAR packaging tool. The per-JAR scans found all 339 nested
entries, including the Spring Security, Nimbus and AMQP/Netty gaps, and
reported zero matching vulnerabilities. Trivy also matched all 150 unique
external JAR paths from the previous Java 21 Surefire classpaths to package
URLs and reported zero vulnerabilities across 154 package records. Those
classpaths include test libraries such as JUnit, Mockito and AssertJ as
well as compile/runtime libraries. The shipped runtime inventory comes
from the Boot JARs. The effective POM records plugin versions. Plugin
transitives, optional dependencies absent from the assessed classpaths
and code lacking package evidence remain coverage gaps.
[Trivy Java coverage](https://trivy.dev/docs/v0.76/guide/coverage/language/java/)

## Source and secrets

The source assessment used Git-tracked paths and the two pending Assignment
A deliverables. It verified that ignored runtime data, private env files,
keys, generated Secrets, kubeconfig, Terraform state, logs, caches and build
outputs were absent from the tracked set. Five tracked Helm symlinks alias
already-assessed public source files. File contents were copied byte for
byte. Markdown used the filename-suffix workaround validated in Phase 11.
The first positive-control run found ignored test directories and the
Terraform example. The retry uses neutral filenames for the skipped
contents. Built-in controls demonstrate inspection for the marker rule.
Path-specific rules, historical Git objects, secrets hidden by encoding and
private runtime inputs fall outside the demonstrated coverage.

| Coverage measurement | Result |
| --- | ---: |
| Files tracked at assessment | 201 |
| New Phase 12 files included | 2 |
| Intended paths | 203 |
| Unique files exported and marker-verified | 198 |
| Symlink aliases with their targets verified | 5 |
| Markdown files verified | 22 |
| Files that needed neutral-path retry | 22 |
| Remaining coverage gaps | 0 |
| Findings in original content | 0 |

## Infrastructure misconfiguration

| Scope | Critical | High | Medium | Low | Validation detail |
| --- | ---: | ---: | ---: | ---: | --- |
| Eight Dockerfiles | 0 | 2 | 0 | 8 | Trivy flags inherited image user for RabbitMQ and Keycloak, plus missing explicit Dockerfile HEALTHCHECK in all eight |
| Five rendered Helm profiles | 0 | 4 | 24 | 17 | 54 public resources and nine synthetic Secret schemas passed the existing verifier |
| Kind Kubernetes source | 0 | 10 | 7 | 14 | Six files recognized. 31 findings in test/canary workloads, separate from deployed application Helm profiles |
| Terraform source | 0 | 0 | 0 | 0 | One root module, 51 passed built-in checks and native schema validation passed |
| Compose | — | — | — | — | Trivy recognized zero targets. Five native Compose profile validations passed with synthetic inputs |
| Ansible | — | — | — | — | Trivy recognized zero targets. Three native Ansible syntax checks and targeted local controls reviewed |

- **Helm.** Keycloak's writable root is a real High finding. Startup
  augmentation currently requires writable paths. A low-severity
  finding also records GID 0. The other three High findings reference
  a token endpoint variable and two initialization scripts that use
  Secret-sourced environment variables. Manual review confirmed those
  flagged snippets contain references, with no embedded credential
  values. Eleven Medium ConfigMap findings cover nonsecret settings or
  script text. Thirteen Medium registry rule findings refer to deliberate
  local aliases whose index, manifest and config were independently
  verified. Sixteen Low UID/GID threshold findings include database and
  vendor identities. Preserve the raw counts when reviewing applicability.
- **Workload controls.** The rendered and running workload profiles
  use non-root UIDs, RuntimeDefault seccomp, dropped capabilities,
  explicit probes and resource bounds. Eight workloads use a read-only
  root. The combined main-container requests and limits are 2,112 MiB
  and 4,912 MiB. All nine Services are ClusterIP. Nine NetworkPolicies
  constrain ingress and egress to the reviewed dependency graph and
  allow DNS. The nine workload ServiceAccounts denied Secret reads and
  their Pods do not mount API tokens. No populated Secret was retrieved.
- **Storage.** Four project claims are Bound using the local standard
  class and carry Helm's keep annotation. The PV reclaim policy is
  Delete. Helm release retention protects the claim during Helm lifecycle
  operations. Accidental PVC deletion still risks persistent data.
- **Dockerfiles.** The Dockerfile check does not resolve inherited image
  users. Docker config confirmed Keycloak has UID 1000 and RabbitMQ
  has an unset image USER. Helm supplies non-root identities for both.
  The RabbitMQ image uses its vendor entrypoint in Compose. This assessment
  recorded explicit Kubernetes probes, plus Compose healthchecks, for
  the deployed profiles. Consumers running an image standalone need to
  supply health and user controls where applicable.
- **Compose.** The only published host addresses are `127.0.0.1`. No
  assessed service requests privileged mode, host networking, or Docker
  socket mounts. The combined gateway profile keeps only Kong's port
  published. Older local profiles still publish internal development ports
  to loopback and their write, capability and pull-policy controls vary.
  Native validation checks the merged model without starting containers.
- **Ansible and Terraform.** Trivy's experimental Ansible analysis covers
  cloud resource modules. This project uses local host and Docker checks,
  files and templates. Native inspection verified local inventory, enabled
  host-key checking, disabled privilege escalation and runtime directory
  and file modes `0750` and `0640`. Terraform configures a local bridge and
  named volume via the Docker socket. Its provider schema check passed
  after approval for the sandbox-restricted local plugin handshake.
  No Terraform plan/apply or Ansible playbook execution was required.
  [Trivy Ansible coverage](https://trivy.dev/docs/v0.76/guide/coverage/iac/ansible/)

## Reproducing the baseline

Use the project Python environment with PyYAML, Git, Trivy 0.76.2, Docker
with Compose, Kind, kubectl, Helm, Terraform with the existing local
Docker provider, Ansible, and Maven configured for Java 21. Existing
packaged artifacts and Surefire XML are required for the measured Java
artifact and recorded classpath scope. The script reports missing JARs
and unavailable recorded classpath entries. Assignment A reused the
Phase 11 artifacts.

From the repository root, inspect the cache metadata and available host
resources before refreshing an expired database. The refresh commands run
sequentially and require registry access.

```bash
du -sh logs/trivy-cache
trivy --cache-dir logs/trivy-cache --version
trivy --config '' --cache-dir logs/trivy-cache image --download-db-only --skip-version-check --disable-telemetry
trivy --config '' --cache-dir logs/trivy-cache image --download-java-db-only --skip-version-check --disable-telemetry
```

With `JAVA_HOME` set to Java 21, run the assessment against the local cache.
Docker and Kind access is required for the image identity checks. The IaC
scope uses only synthetic Compose inputs and public Helm renders.

```bash
python3 security/trivy/assess.py images java source config
```

Use a subset of the four scope names to reproduce an individual group.
Reports, transient inputs and logs are confined to
`logs/phase12/assignment-a/`. Each invocation uses a new evidence directory.
Image and source reports remove raw secret matches and snippet text.
Vulnerability and misconfiguration findings are retained at every severity.
A scanner execution error is recorded as a failed scan and returns a
nonzero result. Success with findings is baseline evidence. Assignment B
will define the release gate.

## Runtime and resource observations

The final Kubernetes API readiness endpoint returned `ok`. All nine
ConnectBridge and nine system Pods held their baseline UIDs, image IDs,
readiness and restart counts. Helm revisions remained data 1, identity 2,
messaging 3, app 6 and gateway 1. All eight PVC/PV object identities and all
four bindings matched the baseline. The nine live NetworkPolicy specs
matched their public renders after accounting for empty rule lists omitted
by the API. All 27 `get`, `list` and `watch` Secret authorization checks
were denied. Strict server-side dry runs under Helm's field manager
validated all 54 public resources.

| Host checkpoint | Available RAM | Swap used | Available disk |
| --- | ---: | ---: | ---: |
| Initial | 3,989 MiB | 1,645 MiB | 69 GiB |
| Before database refresh completed | 2,943 MiB | 1,854 MiB | 69 GiB |
| Minimum at scan checkpoints | 4,206 MiB | — | approximately 68 GiB |
| Peak scan-checkpoint swap | — | 3,105 MiB | — |
| After runtime verification | 4,761 MiB | 3,026 MiB | 69 GiB |

Java index extraction briefly increased swap I/O and full memory pressure.
Observed swap use reached about 3,162 MiB. Scans started after pressure
subsided and ran sequentially with bounded concurrency. The host OOM
counter stayed at zero. The node reported Ready with no memory, disk or
PID pressure at both endpoints. The cluster reported no new OOM events.

The assessment script and this verification report are the only new
repository files. Both are unstaged and uncommitted. The README, tracked
deployment configuration and locked artifacts retain their released
versions. JSON scans, image manifest and config identities, historical
package deltas, resource checkpoints and live verification are in
`logs/phase12/assignment-a/`, with the consolidated scans under
`verified-a/` and the final source-content confirmation under
`source-final/`.

## Assignment B handover

1. Prioritize Keycloak's two High findings and its writable-root exception.
   Evaluate a supported Keycloak image for the fixed JVM and JRE Guava
   versions. Validate startup with explicit writable mounts or vendor-built
   augmentation before hardening its root filesystem.
2. Triage RabbitMQ's 48 fix-listed rows and the 40 OpenSSL rows across
   Kong and the four application images. Validate official distribution
   packages, assess reachable components and test any replacement images
   against the existing business and rollback checks.
3. Resolve the Kong OSS lifecycle uncertainty and identify a supported
   replacement path. Preserve exact OCI artifacts, provenance and
   reviewed manifests before making image locks portable.
4. Define the blocking policy in Assignment B for validated secrets,
   applicable High/Critical findings, scan failures and database freshness.
   Require explicit coverage evidence and time-bounded, reviewed exceptions.
   Track vendor-only components, local fixture findings, the PV Delete
   recovery risk and ConfigMap rule applicability separately in the policy.

# Assignment B — remediation, provenance and security gates

## Result and boundaries

Assignment B built and scanned seven separate Linux amd64 candidates. The
original Helm and Compose locks, deployed image artifacts, and persistent
volumes were preserved. No candidate was loaded into Kind or selected by a
live workload. PostgreSQL was retained as an unchanged verified baseline
artifact. The release gate remains blocked by the current locked
deployment's High findings. Phase 12 remains open for Assignment C.

| Milestone | Verification evidence |
| --- | --- |
| 12.5 Triage and remediation | 539 image/package rows grouped into 248 unique triage entries; 88 patch-associated rows removed in six candidates; isolated smoke tests; both Keycloak High findings retained for disposition |
| 12.6 Provenance and portability | Verified the six public upstream digest chains; independently verified OCI manifests, configs and blobs for each candidate and linked their scan reports |
| 12.7 Policy and exceptions | Versioned gate policy and eight exact proposed exceptions; none approved |
| 12.8 Automated gate | Eight preliminary tests and an end-to-end evaluation of the current locked deployment |

Ignored evidence is under `logs/phase12/assignment-b/`. It includes
`vulnerability-triage.json`, `candidate-comparison.json`,
`upstream-provenance.json`, `candidates-verified-20261205/`,
`smoke-isolated/`, the IaC and source runs, the gate output and cluster
comparison. Application image findings were deduplicated for patch planning
and retained individually in the reports. Installed package matches
establish package applicability. Runtime exposure depends on the vendor
build and enabled functionality.

## Packages and candidate results

The signed Ubuntu archives supplied the exact package revisions below.
The candidate build checked every installed pin with `dpkg-query`.
The comparisons use the same Trivy 0.76.2 cache snapshots as Assignment A
and match advisories to installed packages. Trivy reported zero Critical
findings and zero image secrets in every candidate.

| Candidate | Critical | High | Medium before → after | Low | Fix-listed before → after | Total before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RabbitMQ 4.4.1 | 0 | 0 | 100 → 52 | 5 | 48 → 0 | 105 → 57 |
| CRM | 0 | 0 | 62 → 54 | 15 | 8 → 0 | 77 → 69 |
| Inventory | 0 | 0 | 62 → 54 | 15 | 8 → 0 | 77 → 69 |
| Billing | 0 | 0 | 62 → 54 | 15 | 8 → 0 | 77 → 69 |
| Middleware | 0 | 0 | 62 → 54 | 15 | 8 → 0 | 77 → 69 |
| Kong OSS 3.9.5 | 0 | 0 | 55 → 47 | 6 | 8 → 0 | 61 → 53 |
| Keycloak 26.8.2 optimized | 0 | 2 | 30 → 30 | 33 | 6 → 6 | 65 → 65 |

- **RabbitMQ.** The Resolute OpenSSL packages `libssl3t64`, `openssl`
  and `openssl-provider-legacy` moved from `3.5.5-1ubuntu3.7` to
  `3.5.5-1ubuntu3.8`. The util-linux family moved from revision
  `3ubuntu2.2` to `3ubuntu2.4`, preserving the bsdutils epoch and the
  login package's full version string. `perl-base` moved from
  `5.40.1-7ubuntu0.4` to `5.40.1-7ubuntu0.5`. The 48 removed rows
  cover nine OpenSSL advisories, util-linux CVE-2026-76642 and
  CVE-2026-78408, and Perl CVE-2026-48959, CVE-2026-48961, CVE-2026-48962,
  CVE-2026-7017 and CVE-2026-9538. The candidate ran as UID/GID 999 with
  a read-only root, ten durable quorum queues, the dead-letter policy,
  all three expected permission tuples, successful authentication of all
  three synthetic principals and no broker alarms. The isolated smoke
  checked topology and authorization. A full timed retry and replay
  regression remains a promotion check. [Ubuntu OpenSSL CVE](https://ubuntu.com/security/CVE-2026-107493) · [Ubuntu util-linux CVE](https://ubuntu.com/security/CVE-2026-76642) · [Ubuntu Perl CVE](https://ubuntu.com/security/CVE-2026-48961)
- **Java and Kong.** The shared Noble update moved `libssl3t64` and
  `openssl` from `3.0.13-0ubuntu3.17` to `3.0.13-0ubuntu3.18`.
  It removed both package rows for CVE-2026-107493, CVE-2026-107496,
  CVE-2026-121482 and CVE-2026-84786 in each of the five images. All four
  application JAR SHA-256 values matched the corresponding locked image.
  Every service reached HTTP 200 readiness against a disposable PostgreSQL
  database and rejected unauthenticated API access with HTTP 401 under
  its original non-root/read-only configuration. Kong parsed the
  existing declarative configuration, returned HTTP 200 readiness and
  HTTP 404 for an unmatched route, and kept the Admin, Manager and cluster
  listeners closed. The isolated Kong test did not exercise the upstream
  route, rate limiting or body-size plugins end to end. Kong warned of a
  1024 file-descriptor limit in the test container. [Ubuntu OpenSSL CVE](https://ubuntu.com/security/CVE-2026-107496)
- **Kong OSS maintenance.** The public 3.9.5 Ubuntu index and amd64
  manifest matched the released recipe. The existing compatible version
  accepted the signed Ubuntu updates. The published Kong Enterprise 3.9
  sunset date is December 12, 2026. The checked OSS release and security
  policy establish the shipped release and disclosure mechanism. An
  actively maintained, compatible OSS replacement or a 3.9 maintenance
  commitment remains unverified. [Kong OSS release](https://github.com/Kong/kong/releases/tag/3.9.5) · [OSS security policy](https://github.com/Kong/kong/security/policy) · [Enterprise version policy](https://developer.konghq.com/gateway/version-support-policy/)

### Keycloak disposition

| Finding | Disposition |
| --- | --- |
| CVE-2026-102554, Guava `33.6.0-jre` | Still High in both scans. The vendor advisory concerns native Java deserialization of untrusted input. Guava publishes the patched `33.7.2-jre` alongside the Android build named by Trivy. The documented local token and OIDC flows do not establish a deserialization exposure. A supported Keycloak bundle with the fixed library was not verified. Keep open pending an upstream image. |
| CVE-2026-91403, OpenJDK `1:21.0.13.1.2-1.2.el9` | Still High in both scans. The advisory concerns Java client certificate trust. Red Hat's RHEL mitigation is the CA package update tracked by CVE-2026-114406 rather than a JDK RPM carrying that CVE. Both images already contain the advisory revision `2026.2.92_v9.0.319-90.3.el9_8`. The JVM resolves its CA store to `/etc/pki/ca-trust/extracted/java/cacerts`, which supports scoped review of the vendor backport. Keep the scanner finding active pending that review and explicit approval. |

Local Keycloak uses a PostgreSQL backend, internal HTTP, a loopback
frontend, restricted egress and no configured external TLS identity
brokering. These controls bound the assessed deployment's exposure. The
optimized candidate does not replace vendor libraries or regenerate any
live identity material. [Guava release](https://github.com/google/guava/releases/tag/v33.7.2) · [Red Hat OpenJDK advisory](https://access.redhat.com/security/cve/cve-2026-91403) · [Red Hat RHEL 9 CA erratum](https://access.redhat.com/errata/RHSA-2026:88459)

Startup augmentation previously required writes to the Keycloak
installation, including optimized Quarkus artifacts and persisted build
configuration. The candidate runs `kc.sh build` with PostgreSQL,
health and metrics during the image build, then starts with
`start --optimized --import-realm`. It reached readiness, issuer
discovery and JWKS with a read-only root and UID 1000. The only writable
filesystem paths supplied to the test were `/tmp` and
`/opt/keycloak/data/tmp`; realm import was read-only and durable identity
state used the isolated database. Helm offers this hardened setup
through `keycloakOptimizedManifest`, checked against the identity image
manifest in the chart lock. The candidate chart passed strict lint and
13 server-side dry runs. All five default profile renders remained
byte-identical to Assignment A. [Keycloak container build guidance](https://www.keycloak.org/server/containers)

## Infrastructure findings

| Assignment A rule or group | Count | Disposition |
| --- | ---: | --- |
| Dockerfile DS-0002 | 2 High | Keycloak inherited UID 1000, a confirmed source detection gap. RabbitMQ's released image leaves USER unset, Helm enforces UID 999, and the candidate sets UID/GID 999 explicitly. |
| Dockerfile DS-0026 | 8 Low | Local deployment limitation. Compose and Helm provide startup, readiness, liveness or configured healthchecks. Standalone image consumers need their own probes. |
| Helm KSV-0014 | 1 High | Confirmed in the live configuration. Optimized candidate and matching Helm option verified. Promotion pending. |
| Helm KSV-0109 | 3 High | Verified false positives: public token URL and two scripts that read Secret-sourced variables. |
| Helm KSV-01010 | 11 Medium | Verified public settings or SQL/shell references in the rendered ConfigMaps. Secret access remains denied to the workload ServiceAccounts. |
| Helm KSV-0125 | 13 Medium | Local registry aliases are an environment limitation. Exact digest, manifest and config verification compensates. |
| Helm KSV-0020, KSV-0021 and KSV-0116 | 17 Low | Vendor and database numeric IDs, including Keycloak GID 0. Non-root and capability controls retained. |
| Kind KSV-0014 and KSV-0118 | 10 High | Test-only fixtures hardened with read-only roots and Pod security settings. HTTP fixtures retain narrow writable content mounts. Ten strict server-side dry runs passed. |
| Kind KSV-0125 | 7 Medium | Test-only digest-pinned BusyBox with `Never` pull policy. |
| Kind KSV-0020 and KSV-0021 | 14 Low | Test-only UID/GID thresholds. |

The second configuration scan reported **21 Kind fixture findings**, down
from 31, with zero High findings after hardening. The candidate identity
render dropped KSV-0014. It retains the identified High Secret-reference
false positive. The default Helm profiles retained 45 rows, including
four High. Scanning the two additional candidate Dockerfiles produced
four more rows. DS-0001 flags the named BuildKit context as a tag even
though the builder independently verifies its OCI content. DS-0026
covers missing Dockerfile healthchecks, with runtime probes assessed
separately. There were no Critical infrastructure findings.

## Image provenance and fresh-checkout preparation

The analysis verified registry index → Linux amd64 manifest → config
for the six distinct public `FROM` references in the application,
broker, database, identity and gateway recipes. The intermediate
`upstream` alias in the Keycloak Dockerfile is a build stage. Candidate
builds used a local OCI export from each released digest. The builder
verified the platform manifest plus config and layer digests before
passing the layout to BuildKit. It verified the output manifest and
config, checked Trivy's resolved image and wrote the scan checksum.
This process avoids BuildKit trying to resolve the local image name
through Docker Hub. Candidate tags are local aliases. Exact OCI content
and evidence verify their target.

| Build input | Reproduction path |
| --- | --- |
| PostgreSQL | `database/postgresql/Dockerfile`, pinned PostgreSQL Alpine source |
| RabbitMQ | `messaging/rabbitmq/Dockerfile`, pinned RabbitMQ source and Pebble removal |
| Keycloak | `identity/keycloak/Dockerfile`, pinned upstream and UBI images, SHA-256 and vendor signature checked SQLite RPM |
| Java applications | `services/<module>/Dockerfile`, pinned Temurin, exact base OS security revisions, Java 21 Maven reactor artifact |
| Kong | `gateway/kong/Dockerfile`, pinned 3.9.5 Ubuntu image and exact util-linux revisions |
| Candidate overlays | `security/trivy/candidates/`, released or independently reconstructed OCI base, exact Ubuntu pins or optimized Keycloak build options |

On a fresh checkout, prepare source-based candidates under unused
local names. Java 21 `mvn -B -f services/pom.xml verify` recreates the
four JARs. With the project cache available or refreshed, build each
listed recipe sequentially for `linux/amd64` using
`docker buildx build --load --platform linux/amd64 --provenance=false`.
Use the recipe's containing directory as build context and a distinct
local tag such as `connectbridge-phase12-prep/<name>:<run-id>`.
The pinned registry and signed distribution inputs can be obtained
without deployment credentials. Obtain each tagged image's repository
digest and selected manifest using Docker image inspect and populate a
separate JSON inventory in the chart lock's `source`/`manifest` format.
Run `candidates.py --base-lock <inventory> --tag <run-id> <image-names>`
to verify those inputs and build patched candidates. Document the
preparation and base scans before treating any reconstruction as a
replacement. This assignment executed the candidate build procedure
against the verified released OCI content. The full fresh-checkout
reconstruction was not exercised.

To transfer the exact artifacts, export the OCI content for the relevant
digests with Docker, checksum the archives, and retain the manifest,
config and candidate-provenance records along with them. Check both
archive hash and loaded manifest/config after transfer. The existing
`deployment/helm/load-images.py --check` verifies lock parity once the
approved content is available on Docker and the designated Kind node.
Package archives may retire old versions. Local build timestamps,
package output and Java build inputs can change digests. A portable
artifact store, verifiable attestations and signed provenance are Phase
14 work.

## Security policy and execution

`security/trivy/policy.json` uses 48 hours for the daily vulnerability
database and 96 hours for the roughly three-day Java index. These allow
one extra day for transient registry failure while requiring recent data.
The gate validates the published data timestamp, rather than the time
someone copied the cache. It checks scan execution and report shape,
exact deployed image identities, Java targets, configuration targets,
native validation evidence and source byte hashes with a positive
control for each file. It blocks secret findings, Critical
vulnerabilities, and High vulnerabilities or High/Critical IaC findings
without a valid exception. It reports Medium and Low rows and emits
fix-listed decisions in JSON.

The exception file is a proposal and is never loaded as approvals.
Approved entries require an exact image digest, advisory, package and
installed version, or an exact IaC report, check, resource and finding
fingerprint. Approval, reason, evidence, controls, remediation status
and a valid expiry within 90 days are required. Critical vulnerabilities
and secret findings remain blocking. The proposed eight entries expire
December 19, 2026, and require explicit owner approval.

With selection of the existing fresh image/Java evidence and the
Assignment B config and source evidence, reproduce the release decision:

```bash
python3 -m unittest discover -s security/trivy -p test_gate.py -v
python3 security/trivy/gate.py \
  --evidence logs/phase12/assignment-a/verified-a \
  --evidence logs/phase12/assignment-b/config-b \
  --evidence logs/phase12/assignment-b/source-b \
  --output logs/phase12/assignment-b/gate-result.json
```

Exit `0` means policy passed, `1` means valid evidence has blocking
findings, and `2` means evidence, scanner execution or policy validation
failed. The end-to-end evaluation uses the currently deployed lock.
Separate candidate results remain evidence for promotion review.

## Promotion, rollback and Assignment C

Promotion requires explicit approval of the selected artifacts and
current gate dispositions. Retain the released locks, original OCI
artifacts, PVC/PV identities, database and identity backups, and Helm
revisions before any approved rollout. Stage one release at a time and
check readiness, network controls, the order-to-invoice path, broker
retry and replay, and gateway authorization and limits. Keycloak's
optimized manifest and Helm option must move together. If an approved
rollout fails, restore the previous image references and Helm revisions
with the project kubeconfig and context while preserving storage.
Confirm the original image identities, readiness and durable data.
Candidate approval does not imply approval to change the underlying
database schema, authentication contract or gateway product.

Assignment C should exercise a complete gate pass fixture, scanner and
coverage failures, stale metadata, an expired and mismatched exception,
and digest substitution. Follow with a full pre-promotion runtime
regression and verify restoration to the original release revisions.

### Final deployment and resource checks

All five releases and 18 Ready Pod identities, image IDs, readiness and
restart counts matched Assignment A. All four original PVC/PV bindings
and the eight corresponding object UIDs matched. The API reported ready
and the node showed no memory, disk or PID pressure. No new OOM events
or host OOM kills were observed. The read-only deployment verifier
reconfirmed all original image and workload controls.

The host started with 4,847 MiB available RAM, 2,964 MiB used swap and
69 GiB available disk. Checkpoints through the sequential build, scan and
smoke runs showed a 3,545 MiB RAM minimum and 3,714 MiB swap maximum.
After runtime validation, 4,174 MiB RAM, 3,392 MiB used swap and 68 GiB disk
were observed. The Kind control-plane container used approximately
2.51 GiB at both Docker sampling points. High paging headroom requirements
remain relevant for a full parallel rollout.

# Assignment C — pre-promotion checkpoint

## Milestone status

| Milestone | Evidence at the checkpoint |
| --- | --- |
| 12.9 Security gate validation | 26 passing tests, including 18 synthetic integration cases across valid evidence, prohibited findings, invalid evidence, exception handling and candidate provenance |
| 12.10 Candidate promotion and regression | Existing artifacts verified and all five proposed Helm profiles validated. Promotion and post-promotion regression await approval and a passing candidate gate. |
| 12.11 Final documentation | Pre-promotion evidence recorded here. Final deployment, regression and release evidence remain pending. |
| 12.12 Release readiness | Blocked by the candidate policy decision and approval checkpoint. |

The candidate gate evaluates an explicit proposed image lock separately
from the repository's current release lock. It associates reused candidate
reports with their verified source base, candidate manifest and config,
report SHA-256 and fresh vulnerability databases. It verifies the
checksum association for the selected lock, each staged Helm render and
the IaC report. The synthetic passing case exercises this logic without
granting any real exception. At the initial checkpoint the policy had zero approvals.

## Actual pre-promotion assessment

The seven Assignment B image reports were reused after verifying the
local Linux amd64 manifests and candidate report checksums. PostgreSQL
retains its original image and Assignment A scan. The Java and
unchanged native configuration scopes reuse their existing evidence.
Trivy's December 5 vulnerability and Java databases were within the
48-hour and 96-hour freshness limits at evaluation.

The proposal has **451 vulnerability findings** across eight images,
down from the released baseline of 539. There are zero Critical,
two High, 345 Medium, 104 Low, zero Unknown, six fix-listed rows, and
zero image secrets. The seven candidate image counts match the
Assignment B table. The exact proposal references are listed below.

| Component | Locked Docker reference | Linux amd64 manifest |
| --- | --- | --- |
| postgresql | `connectbridge-phase6/postgres@sha256:6aad1e9a520924daa1ec3443305a9e7b8b5f5bfd9c9360df0e392a47b5725c79` | `sha256:488fa9eb8fd9c14696625d1bc647d5f1dffb0e8c57b8df7ad7815960ae19f3c5` |
| rabbitmq | `connectbridge-phase12-b/rabbitmq@sha256:9dbc9dfc29aced31a94ec599e59ee69a29eb43529918c6efaa7369127ca754c2` | `sha256:9dbc9dfc29aced31a94ec599e59ee69a29eb43529918c6efaa7369127ca754c2` |
| keycloak | `connectbridge-phase12-b/keycloak@sha256:c821c41d9492c27893ec7e1b64999e1691fb15ace67e37e36a672c3e107d06e2` | `sha256:c821c41d9492c27893ec7e1b64999e1691fb15ace67e37e36a672c3e107d06e2` |
| crm | `connectbridge-phase12-b/crm@sha256:428936cd4a6783d1b055fd859ade02c9c7a0b69d1221f4f77a949eae8e21297e` | `sha256:428936cd4a6783d1b055fd859ade02c9c7a0b69d1221f4f77a949eae8e21297e` |
| inventory | `connectbridge-phase12-b/inventory@sha256:4c47f8a22befa162f1d7dc36c6a3796bdb775a415d900cf3dedb92404d53d1fd` | `sha256:4c47f8a22befa162f1d7dc36c6a3796bdb775a415d900cf3dedb92404d53d1fd` |
| billing | `connectbridge-phase12-b/billing@sha256:6b10ca13f3966331c49aaaa1698026fa24e0a6f747037cb40c60b8b5a29f6ab0` | `sha256:6b10ca13f3966331c49aaaa1698026fa24e0a6f747037cb40c60b8b5a29f6ab0` |
| middleware | `connectbridge-phase12-b/middleware@sha256:93e1790d2591f8ca97325e799ca0bf798b1137e3674d7239b861622e3770ca93` | `sha256:93e1790d2591f8ca97325e799ca0bf798b1137e3674d7239b861622e3770ca93` |
| kong | `connectbridge-phase12-b/kong@sha256:346804333de4bd0ad19c2d7ad6071d167eac6eec505a927e9448e2185fe886c0` | `sha256:346804333de4bd0ad19c2d7ad6071d167eac6eec505a927e9448e2185fe886c0` |

The candidate IaC scan reported zero Critical, three High, 33 Medium
and 41 Low findings. The staged Helm render removes the Keycloak
writable-root finding using the verified optimized candidate. The root
is read-only with writable volumes limited to the two tested temporary
paths. The existing startup and health configuration, Secret
references, ServiceAccounts, Services, NetworkPolicies and all four
PVC definitions were checked against the prior configuration.

The Keycloak and RabbitMQ source Dockerfiles now declare the non-root
identities already verified in their candidates. Both Dockerfile High
findings cleared in a fresh scan. The previously proposed exceptions
for those two findings and the writable Keycloak root are unnecessary
for the candidate. The two Keycloak vulnerability proposals from
Assignment B refer to the original image digest. The five remaining
candidate proposals use the exact candidate digest or staged IaC
fingerprint. No exception had been activated at this initial checkpoint.

### Five decisions for the repository owner

| Approval ID | Exact scope | Disposition and residual risk |
| --- | --- | --- |
| C-GUAVA | CVE-2026-102554, `com.google.guava:guava` `33.6.0-jre`, candidate Keycloak manifest above | Native Java deserialization of untrusted data can exhaust memory. The official downloads still identify Keycloak 26.8.2, whose exact candidate contains the affected JAR. Guava publishes the JRE fix. A supported compatible Keycloak bundle with that fix was unverified. Restrict to the local token workflows and existing egress/ingress policies until the vendor ships and verifies the fix. |
| C-JAVA-CA | CVE-2026-91403, `java-21-openjdk-headless` `1:21.0.13.1.2-1.2.el9`, same candidate manifest | The exact image contains `ca-certificates-2026.2.92_v9.0.319-90.3.el9_8` and its JVM resolves to `/etc/pki/ca-trust/extracted/java/cacerts`. RHSA-2026:88459 gives this RHEL 9 backport. Trivy still flags the OpenJDK RPM. This supports a scoped vendor-remediated disposition while retaining the scanner finding for review. Recheck before enabling external TLS integrations or different JVM trust settings. |
| C-CM-APP | KSV-0109, `app.yaml`, `connectbridge-app/middleware` | The exact flagged value is the public internal OIDC token endpoint URL. It carries no credential or query value. |
| C-CM-DATA | KSV-0109, `data.yaml`, `connectbridge-data/postgresql-files` | The flagged PostgreSQL script resolves variables injected from Secrets and uses psql parameter binding. The ConfigMap carries the script only. |
| C-CM-IDENTITY | KSV-0109, `identity.yaml`, `connectbridge-identity/identity-db-files` | The database bootstrap script contains a psql password placeholder and a variable reference. The ConfigMap carries the script only. |

All five proposals require explicit owner approval and would be reviewed
by **December 12, 2026 00:00 UTC**, expiring at **December 19, 2026
00:00 UTC**. The Helm exceptions are individually bound to their report
target and finding fingerprint. Non-root Pods, dropped capabilities,
RuntimeDefault seccomp, missing API token mounts and restricted network
paths stay in place. The scanner's raw findings remain visible.
[Keycloak downloads](https://www.keycloak.org/downloads) · [Guava JRE fix](https://github.com/google/guava/releases/tag/v33.7.2) · [Red Hat OpenJDK disposition](https://access.redhat.com/security/cve/cve-2026-91403) · [Red Hat CA erratum](https://access.redhat.com/errata/RHSA-2026:88459)

### Approval and rollout boundaries

The working Helm lock is unchanged. The proposal was rendered in an
ignored copy with the seven replacement references and
`keycloakOptimizedManifest` set to the optimized image's manifest.
Five strict lints and strict server-side dry runs of 54 public resources
passed. No candidate was imported into Kind and there was no live
release change. The live API reported ready, all five original releases
and all 18 Pods were healthy, and all four original PVC/PV bindings
remained Bound. Business and identity mutations were outside the
pre-promotion scope. The 93-test Java regression is historical and the
complete Maven and post-promotion runtime suites remain pending.

If the owner approves the exact exceptions and authorizes promotion,
rerun the actual gate with the approved entries and require exit 0
before any import or rollout. Capture a fresh rollback baseline with
original images, manifests and values, release revisions, storage
identity, read-only fingerprints of existing business records, audit
journal, broker topology, principal identities and signing keys. Keep
any private baseline evidence under restricted local permissions.
Load the verified candidates under separate Kind aliases and verify
content before updating the locks. Promote identity, messaging, app
and gateway in that order, validating each before continuing. The data
release stays on revision 1 and all workloads retain their original
persistent storage. On failure, stop and restore the affected release
to its original verified Helm revision using the original artifacts.
For a multi-release reversal, restore gateway, app, messaging then
identity. No database rollback, Secret regeneration or volume
replacement is involved.

The final release assessment, post-promotion business regression and
Phase 13 handover remain pending. Kong OSS maintenance and fresh-checkout
OCI reconstruction remain open limitations. Phase 14 should provide a
trusted OCI artifact store and independently verifiable provenance.

Checkpoint evidence is under `logs/phase12/assignment-c/`, including
the 26-test log, candidate manifest and provenance checks, public
renders, dry runs, exact five proposed exceptions, source evidence and
the actual candidate gate output.

```bash
python3 security/trivy/gate.py \
  --candidate-lock logs/phase12/assignment-c/proposal-chart/files/images.json \
  --evidence logs/phase12/assignment-a/verified-a \
  --evidence logs/phase12/assignment-b/candidates-verified-20261205 \
  --evidence logs/phase12/assignment-b/config-b \
  --evidence logs/phase12/assignment-c/config \
  --evidence logs/phase12/assignment-c/source \
  --output logs/phase12/assignment-c/candidate-gate.json
```

The initial pre-promotion decision was **FAIL, exit 1**. The gate has
valid report evidence and blocks the two unapproved Keycloak High
findings and three High KSV-0109 findings. The candidate is ready
for owner review. Phase 12 release approval remains blocked.

### Local exception approval and candidate gate rerun

The owner approved the five exact local-development scopes on December 5,
2026. The versioned policy records C-GUAVA, C-JAVA-CA, C-CM-APP,
C-CM-DATA and C-CM-IDENTITY with a December 12 review and an expiry of
December 19, 2026 at 00:00 UTC. Both vulnerability exceptions match only
`sha256:c821c41d9492c27893ec7e1b64999e1691fb15ace67e37e36a672c3e107d06e2`.
The three ConfigMap approvals retain their exact report targets and
finding fingerprints. The approved resources contain the internal OIDC
endpoint URL or public bootstrap scripts using Secret-sourced psql
parameters. The reviewed URL and scripts contain no embedded credentials.
These approvals are for the local environment and require an explicit
new decision at expiry.

Guava CVE-2026-102554 is a genuine residual vulnerability. Its risk is
temporarily accepted with the existing OIDC scope and network controls.
A supported Keycloak bundle carrying the fixed Guava JRE library remains
a tracking item. For CVE-2026-91403, verification matched the candidate
report checksum, Red Hat's RHEL 9 CA package
`2026.2.92_v9.0.319-90.3.el9_8`, and the candidate JVM's effective
`/etc/pki/ca-trust/extracted/java/cacerts` trust store. The staged
deployment adds no custom JVM trust configuration. Trivy's OpenJDK
finding remains visible with the scoped vendor-backport disposition.
[Red Hat finding disposition](https://access.redhat.com/security/cve/cve-2026-91403) · [Red Hat CA erratum](https://access.redhat.com/errata/RHSA-2026:88459)

The actual candidate rerun passed with exit 0 under these five
approvals. The 451 vulnerabilities and 77 infrastructure findings remain
in the report, including both High vulnerabilities and all three High
ConfigMap findings. The gate used the unchanged verified candidate
images and fresh source evidence covering the updated policy. The
approval proof and rerun are recorded in the ignored Assignment C
directory as `exception-approval-verification.json` and
`candidate-gate-approved.json`. Live promotion remains pending.

# Assignment C — final release checkpoint

The December 5 promotion advanced identity, messaging, application and
gateway while preserving the data release. The December 8 resumption
confirmed the deployed platform and completed the continuity and fresh
security checks. Release approval belongs to the repository owner.

| Milestone | Acceptance evidence |
| --- | --- |
| 12.9 Security gate validation | 26 passing tests, including 18 synthetic integration cases with passing and failing evidence |
| 12.10 Promotion and runtime verification | Seven hardened image identities and the retained PostgreSQL lock, live authentication and network checks, preserved records and storage, and 93 passing Java tests |
| 12.11 Documentation | Phase 12 report and README, followed by a new source assessment of the final working tree |
| 12.12 Release readiness | Released-lock gate, provenance, resource and deployment health evidence, and an unstaged Git inventory for owner review |

## Promotion and runtime regression

| Control | Evidence |
| --- | --- |
| Deployed images and workloads | Eight exact Linux amd64 locks verified against Docker, containerd and CRI. All nine ConnectBridge workloads available and 18 Pods Running and Ready across the cluster. Original image artifacts remained available on Docker and Kind. |
| Helm and storage | Data 1, identity 5, messaging 4, application 7 and gateway 2, all deployed. Four original PVC/PV pairs remain Bound with identical names, UIDs and claim references. |
| Identity | Fresh PKCE checks passed for four human fixtures. Missing PKCE, redirect mismatch, implicit flow, password grant and public client credentials were rejected. Both scoped machine grants passed. Two signing keys and 28 principal fingerprints matched the promotion baseline. |
| Keycloak mounts | The running optimized container had a read-only root, writable `/tmp` and `/opt/keycloak/data/tmp`, and a read-only realm import mount. |
| Gateway | The December 5 post-promotion suite verified token rejection, audience and permission enforcement, authoritative pricing, stable idempotency, route allowlisting, the 64 KiB body limit, correlated timeout and recovery, and POST 20/min and GET 120/min limits despite varied forwarded IP headers. |
| Network | The December 8 run passed 14 allowed paths and five denied paths through the corresponding Service and Pod addresses. The promotion network canaries also verified separate ingress and egress allow and deny rules. The current deployment verifier confirmed ClusterIP service exposure and denied workload ServiceAccount Secret reads. |
| Messaging | The December 5 run recorded three confirmed retry transfers, one confirmed dead-letter transfer, HTTP 401 and 403 replay rejections, an authorized `ACK_SENT` and an `EMPTY` duplicate replay. The verification order retained exactly one invoice. Current topology and queue state matched the baseline, including ten durable quorum queues. |

The current continuity check found all six original orders and all six
original invoices unchanged against the stored row fingerprints. The
23-line replay audit journal retained its original 14-line prefix byte
for byte. Both existing verification orders remained `COMPLETED`.
The continuity check used PostgreSQL read-only transactions.

The interrupted verifier queried both outboxes using the order ID as
`aggregate_id`. Middleware stores `BillingRequested` as an `ORDER`
aggregate keyed by order ID. Billing stores `BillingCompleted` as an
`INVOICE` aggregate keyed by invoice ID. The old predicate returned zero
completion rows. The corrected verifier matches the invoice identified by
both the completed order and Billing's unique order-to-invoice mapping.
It checks the aggregate kinds and keys, payload order and invoice IDs,
the correlation ID on the order and both events, `PUBLISHED` state for
both outboxes and exactly one deduplication row for each event's
corresponding consumer. These verification queries required no new orders.

The post-promotion Maven reactor ended in `BUILD SUCCESS` on December 5
at 12:57:51 WAT with Java 21.0.13.1 and Maven 3.9.12. All ten Surefire XML
reports matched that run. Test totals were 16 HTTP support, 13 CRM, 13
Inventory, 10 messaging support, six Billing and 35 Middleware, for
**93 passed, zero failures, errors or skips**. The December 8 gate test
rerun confirmed 26 passes. Its cases include stale intelligence, missing
or malformed evidence, digest and source checksum changes, prohibited
findings, expired approvals and exact exception matching.

## Released-lock security assessment

Trivy 0.76.2 reused the project cache and refreshed both databases.
The recorded UTC data timestamps were **December 7 13:03:22** for the
vulnerability DB and **December 8 00:58:21** for the Java index.
Downloads completed on December 8 at 10:48:50 and 10:52:15 UTC,
respectively. Both datasets satisfied the 48-hour and 96-hour policy
limits when evaluated.

| Image | Dec 5 original | Dec 5 promoted | Dec 8 released | Dec 8 High / Medium / Low | Fix listed |
| --- | ---: | ---: | ---: | --- | ---: |
| PostgreSQL | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| RabbitMQ | 105 | 57 | 67 | 0 / 62 / 5 | 0 |
| Keycloak | 65 | 65 | 65 | 2 / 30 / 33 | 6 |
| CRM | 77 | 69 | 76 | 0 / 61 / 15 | 0 |
| Inventory | 77 | 69 | 76 | 0 / 61 / 15 | 0 |
| Billing | 77 | 69 | 76 | 0 / 61 / 15 | 0 |
| Middleware | 77 | 69 | 76 | 0 / 61 / 15 | 0 |
| Kong | 61 | 53 | 72 | 0 / 66 / 6 | 0 |
| **Total** | **539** | **451** | **508** | **2 / 402 / 104** | **6** |

The December 5 comparison used the same intelligence and measured 88
fewer package/advisory rows. The December 8 intelligence added 57 Medium
rows to the unchanged promoted content. There were zero Critical or
Unknown vulnerabilities and zero actual secret findings. All six listed
fixes are in Keycloak. Trivy lists Guava `33.7.2-android` for the
installed JRE artifact. A supported Keycloak release carrying the JRE fix
remains an open item. Trivy also lists OpenTelemetry API `1.67.0` and
MariaDB Java Client `3.3.7`, `3.4.5` and `3.5.11` across four MariaDB
advisory rows. These versions require packaging and compatibility review.
The other 502 rows have no fix listed in this assessment.

The gate retains the two Keycloak High rows and the three High Helm
findings in the output. C-GUAVA is a genuine residual vulnerability.
C-JAVA-CA records the effective vendor CA backport with the OpenJDK
scanner finding retained. C-CM-APP, C-CM-DATA and C-CM-IDENTITY match the
exact reviewed ConfigMap false positives. The approval, selector and
expiry records remain as originally approved. Review is due December 12.
All five approvals expire December 19, 2026 at 00:00 UTC.
[Exact policy records](../security/trivy/policy.json)

The Java scans covered seven POM targets, all six packaged JARs and all
150 resolved JARs on the recorded test classpath. The four Boot artifacts
contained 339 nested JARs, all recognized. No vulnerabilities were
reported in these Java scopes. Trivy found 77 infrastructure findings
across the five Helm renders, Kind resources and ten Dockerfiles.
The findings comprised three approved High ConfigMap reports, 33 Medium
and 41 Low findings. Terraform had zero findings and passed provider
schema validation. The first schema check failed at local provider
startup. A separate configuration assessment with a shorter evidence
directory passed, retaining the first run's diagnostics.

Compose and Ansible had zero recognized Trivy configuration targets.
Five native Compose profile checks with synthetic inputs and three
Ansible syntax checks supplemented those formats. The native checks
validate the merged Compose model, playbook syntax and selected controls.
They provide limited coverage of runtime behavior. The Kind cluster
bootstrap file is covered by the source scan and deployment evidence.
The Kubernetes scanner covers the recognized API manifests. Package
metadata still limits separate advisory coverage for PostgreSQL server,
RabbitMQ/Erlang, bundled Kong modules and the vendor Temurin JVM.

## Source coverage and owner handoff

The fresh source inventory covers 214 paths, including 209 regular files
and the verified targets of five Helm symlinks. Positive controls
covered all 22 Markdown files. Neutral filenames recover bytes skipped
by Trivy's default path rules. This confirms inspection for the
positive-control rule. Other rule behavior can depend on path or
encoding. Historic Git objects and ignored private material are outside
the assessed source inventory.

The pre-documentation released-lock evaluation passed with exit 0,
zero evidence errors and zero unapproved blockers. The final decision
is recorded in `released-gate-final.json` using a second source scan
that binds these documents and all other in-scope files to their final
checksums. The local evidence is under `logs/phase12/assignment-c/`.
The `release-20261208-114742-w2lleY` directory contains the gate results,
test summaries, corrected continuity verifier, runtime snapshots and Git
inventory. The matching `-assessment` directory contains the fresh
image and Java reports, per-image comparison and complete vulnerability
inventory. The `c-config-115337` run contains the successful configuration
assessment.

The versioned provenance index matches the original and promoted image
locks, recipe references, platform manifests, CRI configs and historical
Trivy report checksums. Reproducing the exact image identities requires
the retained OCI artifacts. A clean-checkout reconstruction was not
exercised. Signed provenance, a portable artifact store and a verified
maintained Kong OSS replacement remain open. This checkpoint covers
single-node local development. Phase 13 remains pending.
[Image provenance](../deployment/helm/image-provenance.json)
