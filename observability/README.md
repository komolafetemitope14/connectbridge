# ConnectBridge observability

The `connectbridge-observability` Helm release runs one Loki, Alloy and Grafana
replica in the existing local Kind cluster. The five business releases keep
their established configuration and release boundaries.

| Component | Function | Persistent data | CPU request / limit | RAM request / limit |
| --- | --- | --- | --- | --- |
| Loki | TSDB v13 indexes, log storage and LogQL over HTTP | 5 GiB for chunks, index, WAL and compactor | 100m / 500m | 192 MiB / 512 MiB |
| Alloy | Kubernetes API log discovery and forwarding | 256 MiB for source read positions | 75m / 500m | 96 MiB / 256 MiB |
| Grafana | Authenticated log exploration through a provisioned Loki datasource | 1 GiB for Grafana's SQLite database and local state | 75m / 500m | 384 MiB / 512 MiB |

The deployed Grafana 13.4.0 release uses a 384 MiB request and 512 MiB
limit. Grafana and Alloy use the reviewed amd64 glibc-patched images.
[Phase 13 verification](../docs/phase-13-verification.md#final-authorization-and-promotion)

Alloy selects the CRM, Inventory, Billing and Middleware containers in
`connectbridge-app`. It preserves the JSON lines and indexes only
`service_name`, `namespace` and `environment`. Use `| json` when filtering
for a correlation ID. The Role grants Alloy Pod discovery and log reads within
the application namespace. Kubernetes RBAC grants log access at namespace scope,
and Alloy configuration narrows which containers it actually collects.

The observability namespace denies other traffic by default. It permits DNS,
Grafana and Alloy access to Loki, and Alloy's HTTPS access to the exact
Kubernetes API Service and backend IPs. The projected Alloy service account
token is mounted read-only. Loki is a private single-tenant HTTP endpoint.
Grafana requires a local login. The operational access path uses Kubernetes
RBAC and a loopback port-forward.

## Deploy in the existing ConnectBridge Kind cluster

Run these commands from the repository root after provisioning the
[ConnectBridge Kind environment](../infrastructure/kind/README.md). The
project kubeconfig is generated under `data/runtime/config/`. Runtime
values and credentials are generated locally under `data/`, and the
acceptance reports are kept under `logs/`. Git excludes both directories.

The published source describes a local release that uses immutable OCI
identities. Loki can be pulled from its upstream repository. Load the
reviewed local Grafana and Alloy artifacts before importing the lock into
Kind. The exact digests produced by independent rebuilds can differ.
Assess any rebuilt images and proposed locks through the release gate. The
`security/trivy/glibc.py` rebuild requires original business and
observability locks, matching baseline reports and a dedicated output
directory. Appendix records identify the source of the historical
Ubuntu package pins and binary artifacts.
[Phase 13 verification](../docs/phase-13-verification.md) ·
[Released image provenance](../deployment/helm/phase13-image-provenance.json)

```bash
k=(kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge)
h=(helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge)
ns=connectbridge-observability
chart=deployment/helm/connectbridge-observability
lock="$chart/files/images.json"

# Loki uses an upstream image. Load the verified Grafana and Alloy OCI artifacts locally.
loki_image="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["loki"]["source"])' "$lock")"
docker pull --platform linux/amd64 "$loki_image"

python3 observability/configure.py --bootstrap-admin
values=data/phase13-kind/api-values.json
"${h[@]}" lint "$chart" --strict -n "$ns" -f "$values"
python3 deployment/helm/load-images.py --lock "$lock" --platform-import

"${h[@]}" upgrade --install "$ns" "$chart" -n "$ns" -f "$values" --set-json 'paused=["alloy","grafana"]'
"${k[@]}" -n "$ns" rollout status deployment/loki --timeout=150s
"${h[@]}" upgrade "$ns" "$chart" -n "$ns" -f "$values" --set-json 'paused=["grafana"]'
"${k[@]}" -n "$ns" rollout status deployment/alloy --timeout=150s
"${h[@]}" upgrade "$ns" "$chart" -n "$ns" -f "$values"
"${k[@]}" -n "$ns" rollout status deployment/grafana --timeout=150s
```

Complete each rollout and check host headroom before starting its dependent.
The storage class binds claims on first use. Paused deployments can have
Pending claims until they start. The bootstrap command preserves an existing
Grafana Secret and stores credentials as private files under
`data/phase13-kind/`. Keep the Grafana encryption key with the database when
backing it up. The bootstrap password initializes the database on first use.

For an image change, import the reviewed platform using a staged lock and run
`python3 security/trivy/assess.py observability --observability-lock LOCK --observability-values VALUES`.
Pass the resulting evidence to `python3 security/trivy/gate.py` alongside current image,
Java, infrastructure, and source evidence for the original release. Pass
`--candidate-observability-lock LOCK --observability-values VALUES` to evaluate
the proposal. Require exit 0 before starting a rollout. The gate binds the
scanned images and Helm render to the proposed digests and chart inputs.
Use the `observability-config` assessment scope to refresh a changed Helm
render while reusing still-valid image reports for the same locks. Supply
the refreshed report alongside those image reports in the gate invocation.

When the policy contains approved observability dispositions, run the
control verifier against the current live Grafana version and exact assessed
render. Repeat after rollout with the new live version and the released
render. Both runs must occur after approval. Pass the resulting JSON to the
gate with `--observability-controls CONTROL_JSON`.

```bash
python3 observability/verify-controls.py --grafana-version LIVE_VERSION \
  --evidence ALLOY_ASSESSMENT --render ASSESSED_RENDER --output CONTROL_JSON
```

For an OS-only Alloy rebuild, add `--live-alloy-evidence RELEASED_ASSESSMENT`
before rollout. The verifier requires the candidate executable bytes to
match the released executable and checks the live controls against the
released lock. Any findings on the new digest require their own approved
policy entries.

## Use and verify

```bash
"${k[@]}" -n "$ns" port-forward --address 127.0.0.1 service/grafana 3001:3000
```

Open `http://127.0.0.1:3001` and sign in as `cb-admin` using the private
local admin password. Choose **ConnectBridge Loki** in Explore. To select
Middleware logs and parse the structured fields, use
`{service_name="middleware",environment="dev"} | json`.
The chart also provisions **ConnectBridge application logs** after rollout.
Paste a correlation ID into its filter and choose the appropriate time
range. The default `.*` filter includes all application correlation IDs.

```bash
python3 observability/verify.py
# Check the saved dashboard and read logs written before the recorded reboot.
python3 observability/verify.py --dashboard --historical-before 2026-12-08T15:19:38+01:00
# Release verification includes scoped restarts and an expiring network canary.
python3 observability/verify.py --persistence --network
```

Close interactive port-forwards before running the verifier. It issues
unauthenticated, read-only fixture requests and uses their generated
correlation IDs to validate the complete log path. The persistence check
briefly stops Alloy while Loki restarts, then restores Alloy and restarts
Grafana. Run it only during an observability maintenance window.

If log queries are empty, check Loki and Alloy readiness, the Alloy log
tailer and write errors, the API allowlist and the Grafana datasource
health. Check the selected revision and its paused workloads before rollback.

Before upgrading Grafana, record the original revision and image digest. Use
the SQLite online backup API for a live snapshot, or stop the Grafana writer
before copying SQLite files. Protect the database, other persistent files and
Grafana encryption key. Check restore integrity and rehearse the candidate with
a separate writable copy and access restricted to Loki. Take a final
consistent backup immediately before cutover.

If Grafana starts a migration and the upgrade fails, stop the Grafana writer
and preserve a copy of the migrated state for diagnosis. Verify the pre-cutover
backup checksum and SQLite integrity. Restore that backup on the original
claim while Grafana is stopped, with the original file ownership and the
matching encryption key. Start the recorded Grafana image only after the
database restore, then check Helm history, PVC identity, authentication,
provisioning and LogQL. A Helm revision restores workload configuration while
the PVC retains its database schema until the operator restores the snapshot.

Loki keeps 168 hours of logs through its compactor. Retention applies
asynchronously, and the Kind local-path backend does not enforce a disk quota
from the PVC request. The three claims carry Helm's keep annotation. The
storage class uses a Delete reclaim policy, so preserve the claims and
maintain backups separately. The restart checks exercise the existing node
and storage. The local filesystem and SQLite do not provide redundancy across
nodes. Alloy positions help it resume tailing, while in-flight batches still
depend on bounded retries and the source's log retention. Application
metrics and native Prometheus alert evaluation remain private. Grafana
metrics dashboards and external notification delivery remain deferred.

## Private metrics deployment and verification

Use the project kubeconfig and the `kind-connectbridge` context for every
metrics operation. Create the dedicated `connectbridge-metrics` namespace
with the Pod Security Admission `restricted` enforcement label for the
cluster's Kubernetes version. Enable the companion scrape settings in the
`app`, `gateway` and `messaging` Helm profiles with
`--set metrics.enabled=true`. The identity profile already provides the
Keycloak management endpoint. Verify each exact render with strict Helm
lint, Trivy and Kubernetes server-side dry runs before promotion.

Load the two scratch images from verified local OCI artifacts and import
the [metrics release lock](../deployment/helm/connectbridge-metrics/files/images.json)
with `python3 deployment/helm/load-images.py --platform-import --lock <lock-path>`. The pinned
build inputs and assembly procedure are in the
[metrics packaging guide](../security/trivy/candidates/metrics/README.md).
Provision both database exporter roles and Secrets by running
`python3 observability/provision-metrics-databases.py`. The script targets
the two existing Kind PostgreSQL clusters and verifies the role grants.
The chart consumes the generated Secrets by reference. Deploy the metrics
chart with [the reviewed full values](metrics-values.yaml) after those
checks pass.

```bash
helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge \
  upgrade --install connectbridge-metrics deployment/helm/connectbridge-metrics \
  --namespace connectbridge-metrics --values observability/metrics-values.yaml --wait --timeout 150s
python3 observability/verify-metrics.py --output logs/metrics-verification.json
```

The verifier opens a localhost-only port-forward. Use `--persistence`
to exercise one controlled Prometheus rollout restart and `--network`
to run an unprivileged, self-expiring Job that verifies the private
endpoints deny unrelated traffic. Grafana access remains Loki-only.
[Assignment B verification and rollback](../docs/phase-13-verification.md)

## Native alert evaluation

The full metrics values enable one Prometheus alert group. Inspect
`/api/v1/rules` and `/api/v1/alerts` through a localhost-only port-forward.
An alert passes from pending to firing when its condition holds for the
rule's configured duration. Alert state is available in Prometheus.
External delivery and Grafana metrics dashboards remain out of scope.

Validate the assessed config with `promtool check config`, validate
`deployment/helm/connectbridge-metrics/files/alerts.yaml` with
`promtool check rules`, and run
`promtool test rules observability/alert-rules.test.yaml`. With the locked
non-root scratch image, mount the YAML files read-only in a directory the
image user can traverse and give the test process a bounded writable
`/tmp` for its synthetic TSDB. The rule fixture resolves the rule path
relative to its own location.

The operator runbooks link each rule to diagnosis and recovery commands.
The local reversible exercise deliberately pauses only the business
PostgreSQL exporter. Run `python3 observability/exercise-alert.py` with a
private log output path during an authorized verification window. It
restores the original replica count, verifies both PostgreSQL jobs and
checks the metrics Helm revision and exporter Deployment specification.
[Alert runbooks](../docs/observability-runbooks.md)
