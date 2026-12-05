# Phase 11 Assignment A verification

Baseline `a693292468e3a5f4f023fd893983092a4c32cde4`. Checked 4 December 2026. Subphases 11.1–11.4 passed their baseline, packaging, local image import and configuration checks. The application releases were dry-run only. Runtime evidence in this assignment comes from the existing cluster, the Kind image store, two expiring BusyBox network canaries and isolated Docker configuration checks. Application startup and integration acceptance remain for Assignment B.

## 11.1 Existing cluster and enforcement

| Check | Observed |
| --- | --- |
| Cluster access | Explicit `data/runtime/config/kubeconfig.yaml` and `kind-connectbridge`. Kubernetes API `/readyz` returned `ok`. |
| Versions | Kind 0.33.0, Kubernetes 1.37.0, kubectl 1.37.3, Helm 4.3.2, containerd 2.3.4. All five releases passed Helm lint, rendering and live server dry runs. |
| Node | One Ready, schedulable Linux amd64 control plane. No memory, disk or PID pressure reported at baseline. |
| Inventory | 11 active namespaces, nine healthy system Pods, zero application deployments, PVCs, PVs or Helm releases. |
| APIs | Discovery and strict dry-run confirmed `v1` Services, ConfigMaps, Secrets, PVCs and ServiceAccounts, `apps/v1` Deployments and `networking.k8s.io/v1` NetworkPolicies. The canaries used `batch/v1` Jobs. |
| Storage | Default `standard`, `rancher.io/local-path`, `WaitForFirstConsumer`, `Delete` reclaim policy, no expansion. The installed setup script creates the volume directory with mode 0777. |

The node has `10-kindnet.conflist` with `ptp`, `host-local` IPAM and `portmap`. The running Kindnet image is `kindest/kindnetd:v20260820-69b56db7`. Kindnet implements policy through the kube-network-policies controller. On this node, two BusyBox Jobs demonstrated successful baseline Pod IP HTTP access, denied and restored ingress, then denied and restored egress. Each allow returned the expected response body. A repeat distinguished the remote failure exit code from a kubectl transport error. The canaries were scoped by unique labels and their Jobs and owned policies expired automatically. The final cluster inventory returned to nine system Pods, with zero Jobs, NetworkPolicies, PVCs, PVs or Helm releases. [Kind v0.24.0 release notes](https://github.com/kubernetes-sigs/kind/releases/tag/v0.24.0)

Each workload policy defaults to denying ingress and egress except for the application graph in `files/topology.yaml` and TCP/UDP DNS to CoreDNS. Policies rely on Pod identity and namespace labels. The canary verified this single-node IPv4 Pod-to-Pod path. Application Service VIP routing, the complete cross-namespace rules, kubelet health checks and port-forward behavior still require deployment tests. Same-node host traffic, API access and port-forward authorization need their own controls. Namespace boundaries alone provide organization. Keep the installed Kindnet implementation for local use, retain the explicit policies and rerun the canary after a Kind upgrade. If a future local cluster lacks working policy enforcement, evaluate a separate approved Kind environment using the kube-network-policies controller and verify it with traffic tests. [Controller quick start](https://kube-network-policies.sigs.k8s.io/docs/quick-start/)

## 11.2 Chart and release ownership

One dependency-free Helm chart uses five namespace-scoped profiles. Deploy each with the matching namespace and a stable release name. The chart rejects a mismatched namespace. Keep namespaces and the provisioner under Phase 5 infrastructure ownership.

| Release | Profile | Existing namespace | Workloads |
| --- | --- | --- | --- |
| `connectbridge-data` | `data` | `connectbridge-data` | Application PostgreSQL |
| `connectbridge-identity` | `identity` | `connectbridge-identity` | Separate identity PostgreSQL and Keycloak |
| `connectbridge-messaging` | `messaging` | `connectbridge-messaging` | RabbitMQ |
| `connectbridge-app` | `app` | `connectbridge-app` | CRM, Inventory, Billing and Middleware |
| `connectbridge-gateway` | `gateway` | `connectbridge-gateway` | Kong |

Grouping by namespace keeps release operations and failure diagnosis independent without duplicating templates. The application profile shares the same health and JVM conventions across its four services. The observability namespace is reserved for its own milestone. Each Deployment defaults to one replica and uses Recreate to avoid overlapping old and new processes during upgrades. Expect downtime on restart or node failure. The `paused` values list sets selected workloads to zero replicas so a release can start in stages. RabbitMQ uses the stable hostname and node name `rabbitmq` and `rabbit@rabbitmq` for data recovery. Every Service is ClusterIP. Each workload runs as non-root with RuntimeDefault seccomp, no added capabilities, no privilege escalation and no mounted Kubernetes API token. Keycloak keeps a writable container root for its image's startup augmentation. Other workload roots are read-only with explicit writable mounts.

The chart reads the existing PostgreSQL bootstrap scripts, RabbitMQ settings, Keycloak health script and Kong configuration through tracked relative links. Helm packages the linked contents. Kong's single URL rewrite targets the Middleware Service FQDN. The original method and path allowlist, 20/min POST and 120/min GET IP limits, 64 KiB POST plugin limit, Nginx 256 KiB body ceiling and 5-second body timeout, correlation validation and propagation, 1-second connect and 5-second read/write timeouts, and zero upstream retries remain in the rendered configuration. Admin API, Manager, cluster and stream listeners are off. Kong's health listener is loopback-only and uses exec probes. Kubernetes port-forward may alter which source address Kong sees, so validate practical per-IP behavior there.

PVCs request 2 GiB for application PostgreSQL, 1 GiB for identity PostgreSQL, 2 GiB for RabbitMQ and 256 MiB for the Middleware replay audit. Each claim is single-node ReadWriteOnce and marked for Helm retention. An init container creates an owned 0700 subdirectory before the application mounts it. PostgreSQL also gets a separate writable native socket directory in an emptyDir. Verify retention and binding during the deployment milestone. With the installed storage class, deleting a PVC can delete its local PV data. The sizes total 5.25 GiB of claims. Monitor actual host disk use because local-path is node storage and the requested size is not a filesystem quota. Kubernetes starts with fresh volumes and a fresh Keycloak realm. No existing Compose identities, volumes or application data are used.

## 11.3 Local image loading

From the repository root with the verified images present in Docker:

```bash
python3 deployment/helm/load-images.py
python3 deployment/helm/load-images.py --check
```

The first command checks the explicit cluster and node platform, resolves the local digest pins in Docker, tags them and imports sequentially using `kind load docker-image --name connectbridge`. It checks each containerd target via `ctr -n k8s.io images ls`, verifies the linux/amd64 descriptor against the lock and checks the CRI image ID and exact tag through `crictl inspecti`. The second command repeats verification without importing. All eight passed. Identity PostgreSQL reuses the application PostgreSQL image. No source image rebuild, substitution, registry pull or push was needed. Workloads and init containers use `imagePullPolicy: Never`.

| Image name in deployment tag | Local source index prefix | Observed amd64 manifest prefix | Observed CRI config/image ID prefix |
| --- | --- | --- | --- |
| postgresql | `6aad1e9a5209` | `488fa9eb8fd9` | `60f90283ce91` |
| rabbitmq | `fe62b7eef521` | `e8dbc7e7da2d` | `b3159a78d446` |
| keycloak | `32ffe12ad061` | `c1d7df0a0940` | `46d4a680ea76` |
| crm | `2e3be84e5836` | `de9745caf862` | `2bffc3885c2d` |
| inventory | `d9884e134209` | `93d21f3eed0e` | `fdab73fc3e1a` |
| billing | `47c8830417aa` | `b6e4f376e415` | `38fd4c7ecefb` |
| middleware | `1dc31286f568` | `d3904e168036` | `3ccd3d4cfa7f` |
| kong | `c92cf7dd9eda` | `357b77c2bd07` | `bc8df0ae332e` |

The exact reference for each row is `docker.io/connectbridge-local/<image-name>:lock-<full-source-index-hex>`. Full source references and platform manifests are in the [chart image lock](../deployment/helm/connectbridge/files/images.json). The exact runtime mapping, including the full CRI IDs, was recorded in ignored `logs/phase11/images-verified.log`. All imported containerd target digests matched their source indexes. A registry digest identifies a descriptor published in that registry. The Phase 9/10 build indexes identify local artifacts in Docker. The amd64 manifest describes that platform's layers and config. The CRI's image ID identifies the config blob, while some Docker listings report the selected descriptor digest as the image ID. Tags are mutable lookup names even when their names contain a digest. Run the verification command before deployment. If content is missing or different, recover the verified artifact from trusted local storage or investigate its pinned build inputs and repeat provenance and security review before substituting anything.

## 11.4 Settings and bootstrap

- **PostgreSQL and Flyway.** The four apps use `postgresql.connectbridge-data.svc.cluster.local:5432` and their own databases. Each service connects with a restricted application role and migrates with its separate database owner. The Keycloak database and owner are isolated in the identity namespace. Network clients use SCRAM. The native Unix socket is local to the database container's mounted volume and supports the upstream bootstrap entrypoint. Database authentication and role creation were exercised with synthetic values in short-lived containers using tmpfs.
- **Messaging.** Billing and Middleware use `rabbitmq.connectbridge-messaging.svc.cluster.local:5672`, the `/connectbridge` virtual host and their existing scoped users. Only Middleware receives the operator credential. Fresh RabbitMQ definitions use the Phase 8 generator, including durable quorum queues, bounded retry tiers, DLQs and broker-side permissions. The replay audit path is persistent.
- **OIDC.** Host clients acquire tokens through the Keycloak Service forwarded from local port 8090. The exact issuer is `http://127.0.0.1:8090/realms/connectbridge`. Pods fetch JWKS from `http://keycloak.connectbridge-identity.svc.cluster.local:8080/realms/connectbridge/protocol/openid-connect/certs`. Middleware uses the same internal base for `/protocol/openid-connect/token` and separate CRM and Inventory grants. Keycloak advertises the configured frontend and supports the dynamic backchannel. The existing code keeps RS256, issuer, single audience, token and permission validation. The audiences remain `cb-crm-api`, `cb-inventory-api`, `cb-billing-api` and `cb-orders-api`. The fresh realm reuses the verified PKCE, role, audience and service-account mappings with new credentials. The host callback stays on `127.0.0.1:8091`. Compose and Kubernetes use the same local frontend address, so reserve port 8090 for the stack under test and use tokens issued by that stack.
- **Health and logs.** JVM services keep structured UTC logging, the existing correlation header and database-dependent readiness. Liveness excludes external dependencies. Keycloak and Kong use internal exec probes. RabbitMQ readiness also checks local alarms. Kong's proxy is available to the host only through deliberate loopback forwarding.

After Assignment B is authorized, run the following from the repository root. `prepare` creates a new mode-0600 bundle in the ignored mode-0700 `data/phase11-kind` directory, and refuses to overwrite an existing one. `apply` submits it to the explicit Kind API over stdin as nine immutable, externally managed Secrets. All Secret values stay out of chart values, Helm manifests and command output. Keep the bundle with the corresponding data volumes. An initialization script or realm import only creates initial state, so regenerating credentials is insufficient for rotation. Restrict access to both the private bundle and the Kubernetes API. Base64 encoding does not encrypt values, and encryption at rest on this Kind cluster was not verified.

```bash
python3 deployment/helm/provision-secrets.py prepare
python3 deployment/helm/provision-secrets.py apply
```

Use these loopback forwards in separate terminals during deployment verification:

```bash
kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge \
  -n connectbridge-identity port-forward --address 127.0.0.1 svc/keycloak 8090:8080
kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge \
  -n connectbridge-gateway port-forward --address 127.0.0.1 svc/kong 8088:8000
```

## Resource budget

| Workload | Requested memory | Memory limit | CPU request / limit |
| --- | ---: | ---: | ---: |
| PostgreSQL | 128 MiB | 512 MiB | 100m / 1 |
| Identity PostgreSQL | 96 MiB | 256 MiB | 75m / 500m |
| RabbitMQ | 192 MiB | 512 MiB | 150m / 1 |
| Keycloak | 512 MiB | 1200 MiB | 250m / 2 |
| CRM, Inventory and Billing, each | 256 MiB | 512 MiB | 100m / 1 |
| Middleware | 320 MiB | 512 MiB | 150m / 1 |
| Kong | 96 MiB | 384 MiB | 100m / 1 |
| **Total** | **2112 MiB** | **4912 MiB** | **1125m / 9.5** |

Each of the four storage init containers requests 16 MiB and 10m, limited to 32 MiB and 100m. Init and main stages are sequential within a Pod, so the larger main request and limit determine the effective scheduling budget for each resource. The node reports eight CPU, 15,599,108 KiB allocatable memory and 110 Pods. System Pods request 950m and 290 MiB, for a combined scheduling request of 2075m and 2402 MiB. The reported system memory limits cover only some workloads. Aggregate application CPU limits exceed the node's eight cores. Scheduling capacity omits workstation process pressure and says little about JVM startup peaks.

Host `free -h` initially reported 4.8 GiB available and 679 MiB unused swap. During the final image check it reported 5.0 GiB available, 3.9 GiB used swap and 61 MiB unused. Subsequent one-second `vmstat` samples during that check showed occasional 4 KiB/s swap-in and zero swap-out. Disk free fell from 72 to 69 GiB after the imports and checks. Docker reported 671–792 MiB for the Kind control-plane container at two sample points. The Metrics API is unavailable, so `kubectl top` supplied no samples. Application resource use on Kubernetes was not measured. Previous Compose observations were approximately 1.63 GiB for the Phase 9 stack plus 64–72 MiB for Kong. At the final host snapshot, full application memory limits would leave roughly 0.2 GiB of current available memory before additional host, system and startup needs. Treat swap headroom and pressure as a deployment gate. Start sequentially and stop the rollout if sustained paging, node MemoryPressure, OOM kills or probe instability appear.

## Commands and actual results

Run project checks from the repository root. All Kubernetes and Helm API operations used the explicit project kubeconfig and context.

```bash
k=(kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge)
h=(helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge)
mkdir -p logs/phase11
for profile in data identity messaging app gateway; do
  ns=connectbridge-$profile
  helm lint deployment/helm/connectbridge --strict --kube-version 1.37.0 \
    -n "$ns" --set "profile=$profile"
  helm template "$ns" deployment/helm/connectbridge --kube-version 1.37.0 \
    -n "$ns" --set "profile=$profile" >"logs/phase11/render-$profile.yaml"
  "${k[@]}" apply --dry-run=server --server-side --validate=strict \
    -f "logs/phase11/render-$profile.yaml"
  "${h[@]}" install "$ns" deployment/helm/connectbridge -n "$ns" \
    --set "profile=$profile" --dry-run=server --hide-secret
done
python3 deployment/helm/verify-config.py
python3 deployment/helm/provision-secrets.py validate-synthetic
python3 deployment/helm/verify-network.py
python3 deployment/helm/load-images.py --check
git diff --check
```

- **Helm and API.** Five strict lints and five renders passed. The packaged chart rendered identically for all five profiles. A deliberate namespace mismatch was rejected. Kubernetes accepted all 54 public objects in strict dry runs, and all five Helm server-side install simulations passed. A staged application render left CRM at one replica and the other three workloads at zero. Its 21 objects also passed strict server-side dry-run. An initial dry run caught misplaced PostgreSQL environment entries. The corrected manifests passed all schema checks.
- **Configuration.** The cross-profile checker passed 54 resource and nine synthetic Secret checks. The API accepted all nine immutable synthetic Secret definitions in server-side dry runs. The locked Kong image reported `parse successful` for the rendered configuration in a network-disabled Docker container. Kong warned that the Docker test's file-descriptor limit was 1024. No serving Kong process was started.
- **Database bootstrap.** Both PostgreSQL bootstrap paths ran in isolated, network-disabled Docker containers with tmpfs and synthetic credentials. The first run exposed the image's implicit native socket path during initialization. After mounting that path, all eight application and migration roles and the Keycloak owner authenticated to their respective databases. This did not create a Kubernetes volume or exercise a real deployment.
- **Compose regression.** Both Phase 9 identity and Phase 10 combined Compose overlays passed `docker compose config --quiet` using the existing local env and lock files. No Compose services were started. The 93 Maven tests and three gateway runtime verifiers are Phase 9/10 handover results. This assignment changed no Java source and did not rerun those suites.
- **Security and whitespace.** Trivy offline secret scans of the Helm tree, this verification record and both modified bootstrap generators returned zero findings. `git check-ignore data/phase11-kind/bootstrap.json` confirmed the private path is excluded. `git diff --check` plus a whitespace check covering new files found no errors. No populated Kubernetes Secret was written or applied.

## Handoff

The only tracked changes are this record, the new `deployment/helm` chart and tools, and extraction of reusable realm and definition builders from the two existing generators. Their Compose paths and inputs remain in place. Git is on `main` at the handover commit with the Assignment A changes unstaged and uncommitted.

After explicit Assignment B approval, recheck host headroom, the Kind image locks and the network canary. Provision fresh Secrets. Bring up application PostgreSQL first, then identity PostgreSQL and Keycloak, and verify the host token and internal JWKS paths. Install the identity profile with `--set-json 'paused=["keycloak"]'` if starting its database first, then upgrade with `--set-json 'paused=[]'` once it is ready. Start RabbitMQ and verify its topology and permissions. Start the application release after all dependencies are healthy. Begin with `--set-json 'paused=["inventory","billing","middleware"]'` and remove names in successive upgrades to start CRM, Inventory, Billing and Middleware in order. Then validate Flyway, Machine-to-Machine grants, order-to-invoice delivery and replay audit persistence. Start Kong last and verify the loopback and negative routing cases. Capture memory and swap readings at each step. Volume binding, Pod restart recovery, the full cross-namespace policy graph and application HTTP behavior remain deployment-stage evidence.

Phase 12 retains eight fixable Kong OpenSSL package findings, OSS maintenance lifecycle uncertainty, Phase 9 residual vulnerabilities and image reconstruction and digest portability. No vulnerability remediation was performed here. [Phase 9 verification](phase-9-verification.md) · [Phase 10 verification](phase-10-verification.md)

# Phase 11 Assignment B verification

Assignment B started from the verified local artifacts at `a693292468e3a5f4f023fd893983092a4c32cde4` with the Assignment A working-tree changes present. All Kubernetes and Helm commands explicitly selected `data/runtime/config/kubeconfig.yaml` and `kind-connectbridge`. The existing node, CNI, namespaces and storage provisioner were reused. Compose identities, credentials and volumes stayed separate.

## Preflight and dependency rollout

- The preflight found nine healthy system Pods, no releases or claims, a Ready node, and no Kubernetes memory, disk or PID pressure. Node allocatable was 8 CPU, 15,599,108 KiB RAM and 110 Pods. Docker reported about 637 MiB for the existing Kind control-plane container. The 25-second `vmstat -y 1 25` sample showed zero swap-out, intermittent swap-in and declining pressure. Available memory rose from 4,154 to 4,533 MiB, with 198 MiB swap and 68 GiB disk free at the end. Deployments proceeded sequentially using the previously verified local locks. Resource snapshots were recorded through node CRI statistics and host `free`, PSI and `vmstat`. No Metrics Server was installed.
- `provision-secrets.py prepare` and `apply` created and submitted nine new immutable namespace-local Secrets. The bundle is in the ignored private `data/phase11-kind` directory. Helm references these Secrets by name and key. The generated passwords and test identities were used through container environments or private Python input without emitting them.
- **11.5 application PostgreSQL** deployed first as `connectbridge-data` revision 1. The `standard` 2 GiB claim bound through local-path, and the Service is ClusterIP on 5432. Each of the four databases is owned by its Flyway role. All eight runtime and migration users authenticated over TCP, an incorrect password was rejected, and the grant check found zero cross-database connects for these roles. None has superuser, create-database, create-role or replication privileges. Data directories were mode 0700, owned by 70:70. The Unix socket directory had mode 3775 and was accessible only through the database Pod's mount. The first startup probe waited for initialization, and the Pod became Ready without a restart. The bound PV uses reclaim policy `Delete`, and the PVC has Helm's `keep` annotation.
- **11.7 Keycloak** started after identity PostgreSQL. Identity revision 1 held Keycloak at zero replicas until the separate `keycloak` owner authenticated to `cb_identity`. Revision 2 started Keycloak. The host verifier used a loopback forward at port 8090 and verified PKCE signatures, exact issuer, audience, expiry and scoped permissions for all four human fixtures with both public clients. It verified both machine grants and rejected missing PKCE, mismatched redirect, implicit flow, password grant and public-client credentials. The 1 GiB identity claim bound through local-path.
- **11.6 RabbitMQ** initially imported definitions and opened AMQP on 5672, but the first Helm wait timed out. The CLI startup probe exceeded its four-second execution budget under the CPU cap. Revision 2 limited the Erlang probe CLI to one scheduler and bounded its startup, readiness and liveness probe calls at 8, 12 and 8 seconds. The readiness check still requires a running broker and no local alarms. The metrics listener now binds to loopback on 15692. The broker became Ready on the same bound 2 GiB claim. CLI checks observed three durable application topic exchanges, ten durable quorum queues, two DLQs, retry TTLs of 2, 4 and 8 seconds, the at-least-once dead-letter policy and scoped user grants. Its only Service port is AMQP 5672. Erlang distribution has an internal listener and is outside the policy allowlist.

## Applications, gateway and live network policy

- **11.8 Spring Boot** started in dependency order with CRM, Inventory, Billing and Middleware. The first CRM-only Helm install waited for the paused Middleware PVC and timed out. Its `WaitForFirstConsumer` state was expected at zero replicas, and CRM was already Ready. Subsequent upgrades used the selected Deployment's bounded `kubectl rollout status` instead of release-wide waiting. The application release reached revision 4. All Flyway migrations succeeded under the individual migration roles: CRM 2, Inventory 2, Billing 3, Middleware 2. Middleware's 256 MiB audit volume bound when it started.
- **11.9 Kong** started last as gateway revision 1. `/proc/net/tcp` and `/proc/net/tcp6` in the Pod showed only proxy TCP/8000 and loopback health TCP/8100 listening. The proxy saw a 127.0.0.1 peer during Service port-forwarding. Live traffic reached the Middleware Service. Tests with changing `X-Forwarded-For` values still hit the common 20/min submission and 120/min retrieval limit. Local port-forwarded clients share the observed loopback identity. Original client IP and rate-limit behavior behind a future proxy require separate validation.
- **11.10 network controls** allowed all 14 chart graph edges through both Service DNS and direct Pod IP. CoreDNS resolved the application Services. CRM-to-RabbitMQ and Kong-to-PostgreSQL were denied. An expiring BusyBox Job in `connectbridge-observability` could reach CoreDNS but could not reach PostgreSQL, RabbitMQ or Middleware over either ClusterIP or Pod IP. API administrators and anyone granted exec, port-forward, node access or the ability to launch Pods with allowed labels retain privileged paths. Keep those permissions limited.
- The final RabbitMQ probe change uses AMQP TCP startup and liveness checks, plus an exec alarm check for readiness. The broker had restarted once under revision 2 after CLI liveness timeouts during staged application startup. Its previous process shut down gracefully, and Kubernetes reported no OOM kill. The TCP checks avoid starting Erlang CLI processes solely for kubelet liveness. The AMQP listener comes up after broker initialization. The alarm check still holds the broker out of ready endpoints when local alarms are present.

## End-to-end and recovery evidence

`verify-runtime.py gateway --recovery` passed live checks from the actual Kubernetes Kong. Inside Middleware, the internal Keycloak Service returned the canonical issuer and the same key IDs as the host JWKS. Both scoped client-credentials grants passed signature, issuer, audience, expiry and permission checks. The workflow rejected missing, malformed, tampered and wrong-audience tokens and denied an authenticated caller without submit permission. Inactive customer and insufficient stock returned the expected business errors. A valid order for the seeded CRM customer and Inventory product completed for USD 25 through Camel, PostgreSQL and RabbitMQ. Reusing the same idempotency key returned the existing order. SQL showed one idempotency row and one persisted invoice, and both outboxes carried the same correlation ID. The Billing API accepted the inspector's Billing audience and rejected the Orders token. The Middleware operations endpoint denied anonymous and ordinary order access, allowed the inspector and wrote the expected persistent audit entries. Kong rejected internal, unlisted and malformed routes, invalid correlation and both fixed-length and chunked bodies above 64 KiB.

The first outage probe ran after EndpointSlice readiness dropped but while the old Middleware Pod could still be terminating. The assertion failed and the script restored Middleware. The repeat waited for Pod termination. Kong returned a correlated HTTP 504, then returned the same completed order after the replacement became Ready. The audit claim UID, PV name and audit journal checksum matched across the outage, and the persisted invoice count remained one. The chart retains the established 1000 ms connect and 5000 ms read/write settings and zero automatic retries. Backup, disaster recovery and release uninstall retention were outside this test. The `Delete` PV reclaim policy still applies if someone deletes a claim.

The gateway workflow and network suite were repeated after the RabbitMQ probe upgrade. Live SQL grant checks confirmed each runtime role could read its main table, could neither delete from it nor create in the public schema, and could not read Flyway history. All migration history entries named the distinct migration role. RabbitMQ listed authenticated `billing` and `middleware` connections to `/connectbridge` and consumers for `billing.requests` and `billing.results`.

### Verification commands

Run the following from the repository root against the running stack. The gateway verifier creates an order with fresh idempotency and correlation identifiers. Its optional recovery mode temporarily scales only Middleware down and restores it in a `finally` block. Each port-forward is bound to loopback and closed by the verifier.

```bash
python3 deployment/helm/load-images.py --check
python3 deployment/helm/verify-runtime.py identity
python3 deployment/helm/verify-runtime.py gateway --recovery
python3 deployment/helm/verify-paths.py
python3 deployment/helm/verify-deployed.py
python3 deployment/helm/verify-config.py
git diff --check
```

The live deploy checks used `helm upgrade --install`, per-Deployment `kubectl rollout status`, `kubectl get` for releases' resources and events, and `kubectl exec` for SQL authentication, grant checks and RabbitMQ topology. The RabbitMQ Helm upgrades passed server dry runs with the existing release as the field owner. A direct server-side dry run under kubectl's separate field manager rejected changes owned by Helm. No field ownership override was applied. Strict Helm lint and rendering checks, the cross-profile configuration verifier and Python compilation were rerun. Trivy secret scans of the Helm tree and this record reported zero findings. The Phase 9/10 Maven and Docker runtime suite counts remain the handover baseline.

### Final deployment and resources

| Release and namespace | Revision | Ready workloads | Bound claim and Service ports |
| --- | ---: | --- | --- |
| `connectbridge-data` | 1 | PostgreSQL | `postgresql` 2 GiB, TCP/5432 |
| `connectbridge-identity` | 2 | Identity PostgreSQL, Keycloak | `identity-db` 1 GiB, TCP/5432 and TCP/8080 respectively |
| `connectbridge-messaging` | 3 | RabbitMQ | `rabbitmq` 2 GiB, TCP/5672 |
| `connectbridge-app` | 4 | CRM, Inventory, Billing, Middleware | `middleware` 256 MiB, all TCP/8080 |
| `connectbridge-gateway` | 1 | Kong | No claim, TCP/8000 |

All nine workload Pods were Ready with zero restarts on their final revisions. `verify-deployed.py` validated the actual Kubernetes image IDs by following containerd's import index to the locked platform manifest and matching its CRI config digest. It checked init containers, Never pull policy, probes, limits, non-root security settings, absence of API token mounts and denied Secret reads for each workload ServiceAccount. All nine workload Services were ClusterIP with no external addresses. All four claims were Bound with Helm's `keep` annotation and their PVs had the actual `Delete` reclaim policy. The full runtime image and claim output is available in ignored `logs/phase11/assignment-b-deployed-final.log`.

The final one-second CRI sample showed about 1.84 GB of application container memory and 8.56% summed CPU on the CRI scale where 100% is one logical CPU. These are point-in-time readings after the verification traffic. Keycloak used 594 MB, Middleware 255 MB, Billing 217 MB, CRM 217 MB, Inventory 210 MB, RabbitMQ 112 MB, Kong 96 MB, application PostgreSQL 90 MB and identity PostgreSQL 46 MB. Workload swap was zero in the CRI sample. Host available RAM was 2,903 MiB and unused swap was 604 MiB. The final ten one-second host samples recorded zero swap-out. After canary expiry the node was Ready with no MemoryPressure, DiskPressure or PIDPressure, the API returned `ok`, and the observability namespace had no remaining canary Jobs or Pods. Host available RAM was then 2,770 MiB, with 606 MiB swap and 67 GiB disk free. No `SystemOOM` event was observed. Configured resource totals remain 2,112 MiB and 1,125m requested, with 4,912 MiB and 9.5 CPU limited. Sequential startup remains appropriate on this workstation and these samples are not load-test capacity figures. See ignored `logs/phase11/assignment-b-final-stats.log` for per-container CPU and memory.

Assignment B leaves the five releases running for local verification and closes its loopback forwards. The chart probe changes are scoped to RabbitMQ. The three runtime verifiers are under `deployment/helm`, and the existing Compose verifier entry points retain their behavior. Assignment C retains exhaustive integration regression, release upgrades and rollback. Phase 12 retains the previously recorded image and supply-chain findings. The work is unstaged and uncommitted on `main`.

# Phase 11 Assignment C verification

Assignment C ran on 5 December 2026 on the ThinkPad T480. The clean starting
checkout was `main` at `e6afc1e9965c450b1c13a0f27cf6f05e26c622df`, matching the
local `origin/main` reference. The existing single-node Kind cluster ran
Kubernetes 1.37.0, containerd 2.3.4 and Helm 4.3.2. The API returned `ok`, all
nine workload and nine system Pods were Ready, and node memory, disk and PID
pressure were false. Four volumes were Bound. The fresh baseline and raw
evidence are in the ignored `logs/phase11/assignment-c/20261205T095421Z/` directory.
The earlier `*-before.*` files in the parent directory were retained.

## 11.11 Controlled upgrade, rollback and persistence

| Checkpoint | Application Helm revision | Middleware Pod UID | CPU request | Memory request |
| --- | ---: | --- | ---: | ---: |
| Baseline | 4 | `e3e0ce9f-3b57-4bb7-8406-3ec222046f44` | 150m | 320Mi |
| Upgrade | 5 | `4ec504a0-0c1c-4e8b-b69b-3915231ae570` | 200m | 320Mi |
| Rollback | 6, from revision 4 | `be6320ec-9da3-48cc-97db-54cd2b1df9c4` | 150m | 320Mi |
| After outage recovery | 6 | `f7d9015d-e3fc-499c-9efd-d5526d35be5d` | 150m | 320Mi |

Each checkpoint had Ready Middleware and kept its 1 CPU and 512Mi memory
limits. The other eight workload and nine system Pod UIDs were unchanged.
Data revision 1, identity revision 2, messaging revision 3 and gateway revision
1 stayed deployed. Middleware uses the Recreate strategy, with a brief outage
during replacement. The replacement Pods had zero restarts. The other Pods
retained their previously recorded restart counts and termination reasons.

The stored revision 4 values were `profile: app` and `paused: []`. Strict lint
and rendering passed. Comparing the 21 revision 4 objects with the candidate
render and Secret-hidden Helm dry run identified one change, the Middleware
CPU request. A strict Kubernetes API dry run under Helm's field manager
also predicted only that change among the 21 live objects. The first
additional comparison omitted the release ownership annotations Helm injects.
It stopped before applying anything. Including the annotations produced the
expected comparison. The initial sandboxed API read also required approval
for the project's loopback connection.

```bash
k=(kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge)
h=(helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge)
chart=deployment/helm/connectbridge

"${h[@]}" get values connectbridge-app -n connectbridge-app --revision 4 -o json
"${h[@]}" upgrade connectbridge-app "$chart" -n connectbridge-app --reuse-values \
  --set workloads.middleware.resources.requests.cpu=200m --timeout 3m \
  --dry-run=server --hide-secret -o json
"${h[@]}" upgrade connectbridge-app "$chart" -n connectbridge-app --reuse-values \
  --set workloads.middleware.resources.requests.cpu=200m --wait --timeout 3m --rollback-on-failure
"${k[@]}" -n connectbridge-app rollout status deploy/middleware --timeout=125s
# Run the revision 5 verification before rollback.
"${h[@]}" rollback connectbridge-app 4 -n connectbridge-app --wait --timeout 3m
"${k[@]}" -n connectbridge-app rollout status deploy/middleware --timeout=125s
"${h[@]}" history connectbridge-app -n connectbridge-app -o json
```

Revision 6's stored manifest, supplied values and computed values matched
revision 4 byte for byte. The eight locked Docker and containerd image
identities and all running main and init container image IDs matched the
baseline. The four PVC and PV UIDs, claim references and Bound states were
unchanged.

The read-only SQL snapshots matched the original four order and invoice
records individually by ID, status, linkage, invoice count and row
fingerprint. All four were also retrieved through Kong with the existing
owner's access token on revision 5. The revision 5 gateway test added one
completed order and exactly one invoice. Both survived rollback, and all
five were retrieved through Kong on revision 6. The 2,168-byte audit journal
started with eight entries. The revision 5 inspection appended two entries.
Rollback kept the resulting ten-entry journal intact, and the initial
2,168-byte prefix still matched its original SHA-256 hash.

The post-upgrade snapshot captured an additional Ready Pod from the expiring
network test. The first local identity comparison counted it as a workload.
The corrected comparison verified the same eight unaffected workloads and
nine system Pods, and canary expiry was checked independently.

## 11.12 Full regression and release readiness

### Live runtime

The following suites ran on the upgraded and restored release. The upgrade
run omitted `--recovery`. The fresh baseline recorded historical restarts, so
`verify-deployed.py --restart-baseline` compared restart counts and last
termination reasons by Pod UID. A newly seen Pod still requires zero
restarts, and the default invocation still requires zero restarts. The
baseline JSON holds each Pod's `uid` and a `containers` map with its
`restartCount` and `previousTermination` values.

```bash
e=logs/phase11/assignment-c/20261205T095421Z
python3 deployment/helm/load-images.py --check
python3 deployment/helm/verify-runtime.py identity
python3 deployment/helm/verify-runtime.py gateway --recovery
python3 deployment/helm/verify-paths.py
python3 deployment/helm/verify-deployed.py --restart-baseline "$e/baseline-pods.json"
python3 deployment/helm/verify-config.py
```

- Keycloak verified PKCE issuance, the signature, exact issuer, audience,
  expiry and permissions for four human fixtures and both scoped machine
  clients. Middleware verified discovery and matching signing keys from
  inside the cluster.
- Kong and Middleware rejected missing, malformed, tampered and wrong-audience
  tokens and denied insufficient scope. A supplemental retrieval check
  confirmed caller-supplied identity headers granted no access. The workflow
  rejected inactive customers and insufficient stock and used Inventory's
  USD 25 price for the valid order. Each gateway run verified stable idempotent
  submission, a completed asynchronous order, correlated PostgreSQL outboxes
  and exactly one invoice. Billing accepted the inspector's Billing audience
  and rejected the Orders audience.
- Kong retained its route allowlist, rejected invalid correlation IDs and
  bodies above 64 KiB through fixed-length and chunked requests, and applied
  the 20/min POST and 120/min GET limits despite changing forwarded IP
  headers. Its Pod exposed only the configured proxy and loopback health
  listeners.
- The network verifier passed all 14 permitted topology paths and five denied
  paths through the relevant Service and Pod addresses. The unrelated canary
  could resolve cluster DNS and was denied access to PostgreSQL, RabbitMQ and
  Middleware. The standalone `verify-network.py` canary also verified
  baseline HTTP access and separately exercised ingress and egress deny
  and allow rules against the two temporary Pods.
- An additional live check returned 401 for anonymous replay, 403 for
  ordinary users and inspectors, and `EMPTY` for the replay operator. The
  authorized operation appended the two expected audit entries for the
  verified actor and did not publish an event.
- During the controlled Middleware stop, Kong returned HTTP 504 with the
  original correlation ID. The verifier restored one replica in its
  `finally` block. The order and single invoice remained available, with the
  same audit claim and journal hash across the outage. Port checks found no
  listeners left at the four verification ports.

The Phase 9 and 10 reports retain live Compose evidence for a deliberately
expired real token, separate read-own principals, renewed-token idempotency,
cached and expired machine credentials during Keycloak outages, nonempty
dead-letter replay, expired outbox lease recovery and PostgreSQL and broker
outages. Java tests cover decoder failure when a key is unavailable and
ownership enforcement across users and clients. These are separate from the
Kind HTTP checks above, which used the existing realm and an empty DLQ. The
local acceptance covers the single-node Kind deployment with local-path
storage, local HTTP, shared source IP for port-forwards and one replica per
workload.

At the final checkpoint all six completed orders had exactly one invoice.
Authenticated SCRAM read-only queries also found both outboxes published and
one processing row per consumer for each of the two new orders. RabbitMQ
reported ten durable quorum queues, including both DLQs, with zero ready and
unacknowledged deliveries. The journal ended with 14 entries. Its first eight
matched the original hash and its first ten matched the post-upgrade hash.
The two supplemental replay entries and two final inspection entries account
for the additions after rollback.

### Java 21 regression

OpenJDK 21.0.13.1 and Maven 3.9.12 reported `BUILD SUCCESS` in 1 minute
6 seconds. Only the two existing isolated Phase 9B fixture containers were
started, first PostgreSQL and then RabbitMQ. The fixture ports were loopback
only. Both containers returned to stopped state with their existing volumes.
The build ran offline with one reactor thread, 512 MiB JVM heap caps and the
existing private fixture environment.

```bash
reg=(docker compose -p connectbridge-phase9b --env-file deployment/docker/.env.phase8
  -f deployment/docker/compose.yaml -f deployment/docker/compose.phase8.yaml)
"${reg[@]}" start --wait --wait-timeout 75 db
"${reg[@]}" start --wait --wait-timeout 100 rabbit
(
  set -a
  source deployment/docker/.env.phase8
  set +a
  JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 MAVEN_OPTS=-Xmx512m JAVA_TOOL_OPTIONS=-Xmx512m \
    mvn -B -o -T 1 -f services/pom.xml clean verify
)
"${reg[@]}" stop -t 30 rabbit
"${reg[@]}" stop -t 30 db
```

| Module | Tests | Failures | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| HTTP support | 16 | 0 | 0 | 0 |
| CRM | 13 | 0 | 0 | 0 |
| Inventory | 13 | 0 | 0 | 0 |
| Messaging support | 10 | 0 | 0 | 0 |
| Billing | 6 | 0 | 0 | 0 |
| Middleware | 35 | 0 | 0 | 0 |
| **Total** | **93** | **0** | **0** | **0** |

### Configuration, security and host resources

Strict Helm lint, Kubernetes 1.37.0 template rendering and Secret-hidden
Helm server-side dry runs passed for all five profiles. Strict server-side
apply dry runs under Helm's field manager matched all 54 restored objects.
The initial cross-profile comparison found missing Helm management metadata
on a file ConfigMap in the comparison input. Adding the Helm-managed label
produced parity without a live change. `verify-config.py` checked all 54
public objects and nine synthetic Secret schemas. Final Secret metadata
confirmed the nine existing bootstrap Secret UIDs and resource versions
matched the baseline. All nine workload ServiceAccounts were denied Secret
reads, and all workload Services were ClusterIP.

Python syntax validation covered all seven Helm scripts. `docker compose
config --quiet` passed for the Phase 6 base, Phase 8 messaging, Phase 9
identity, Phase 9 application and Phase 10 gateway configurations without
starting any stack for these checks. All eight image locks matched across
the baseline, upgrade and final snapshots. Trivy 0.76.2 scanned the changed
source offline with `trivy fs --scanners secret --offline-scan`. A separate
scan caught a synthetic built-in rule marker in a copy of each changed
file. The first coverage check missed the two Markdown files. Byte-for-byte
copies with a scanned filename suffix confirmed coverage for both documents.
The original content produced zero findings across all three files.
A separate literal check found no known local credential values in
the changed source or assignment evidence. `git diff --check` passed.
Git exclusion checks covered the runtime credential paths, evidence,
Python bytecode and Maven outputs.
The prior fourteen evidence files retained their original hashes.

| Host checkpoint | Available RAM | Swap used | Free disk |
| --- | ---: | ---: | ---: |
| Baseline | 4,734 MiB | 18 MiB | 69 GiB |
| Upgraded and Ready | 4,314 MiB | 17 MiB | 69 GiB |
| Rolled back and Ready | 4,508 MiB | 568 MiB | 69 GiB |
| Before Maven | 4,186 MiB | 698 MiB | 69 GiB |
| Post-Maven runtime check | 3,913 MiB | 915 MiB | 69 GiB |

`free`, `vmstat`, Linux memory PSI, host OOM counters and node conditions
were sampled throughout the active steps. Minimum sampled available RAM
during Maven was 3,556 MiB. Swap activity increased, with Maven's
10-second memory PSI peaking at 0.18% for both some and full stalls.
No host OOM kill, Kubernetes OOM event, sustained memory pressure or new
workload restart was observed. Application CRI working sets totaled
approximately 1,633 MiB at baseline and 1,758 MiB after Maven, including
234 MiB for Middleware. Those are point-in-time readings
from the existing node. Configured steady-state reservations were 1,125m
CPU and 2,112 MiB RAM.

### Release handover

Milestones 11.11 and 11.12 passed. All five releases are healthy on their
restored configuration. All original PVC and PV identities remain Bound.
The expiring network Jobs and Pods cleared and all six test ports were
closed. Assignment C ended with three changes ready for release review:
the README, this report and `deployment/helm/verify-deployed.py`.

Phase 12 inherits the locked artifacts and earlier findings. Phase 9
recorded 62 Keycloak findings, including two High findings, 53 findings per
business image and 84 RabbitMQ findings. Phase 10 recorded 43 Kong findings,
including eight fixable OpenSSL package findings, and left Kong OSS 3.9.5
maintenance status unresolved. Review the inherited findings, provenance
and lock portability before replacing any image. This assignment's security
checks validate current configuration, image identity and changed-source
secret hygiene. [Phase 9 verification](phase-9-verification.md) ·
[Phase 10 verification](phase-10-verification.md)
