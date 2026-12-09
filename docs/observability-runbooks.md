# ConnectBridge alert runbooks

Use the project kubeconfig for every cluster command. Prometheus evaluates
the rules every 30 seconds. Inspect pending and firing alerts through the
private Prometheus API. Use Grafana for authenticated Loki queries.

```bash
k=(kubectl --kubeconfig data/runtime/config/kubeconfig.yaml --context kind-connectbridge)
h=(helm --kubeconfig data/runtime/config/kubeconfig.yaml --kube-context kind-connectbridge)
"${k[@]}" config view --minify -o jsonpath='{.current-context}'
"${k[@]}" -n connectbridge-metrics port-forward --address 127.0.0.1 svc/prometheus 19090:9090
```

In a second terminal, query `http://127.0.0.1:19090/api/v1/alerts` and
`/api/v1/rules` with `curl --fail --max-time 8`. Record UTC timestamps,
alert name and affected component. Stop the port-forward when finished.
For application dependencies, use the Grafana Loki datasource and filter
`{namespace="connectbridge-app", service_name="middleware"} | json`
by time, relevant fields and service. Use a known correlation ID in the
log query when tracing a supported request. Keep credentials and business
identifiers out of incident summaries and alert labels.

## Service or scrape target unavailable

**ScrapeTargetUnavailable** indicates a down scrape or an absent job
series for one minute. Query `up` and check `/api/v1/targets?state=active`
for the last scrape error. Use `kubectl get pods,svc,endpointslices,networkpolicy`
in the matching namespace. Apps use `connectbridge-app`. Kong, RabbitMQ,
and Keycloak use `connectbridge-gateway`, `connectbridge-messaging`, and
`connectbridge-identity`, respectively. Prometheus and exporters use
`connectbridge-metrics`. Check release history with
`"${h[@]}" -n connectbridge-metrics history connectbridge-metrics`.
For failed endpoints, check readiness, DNS and matching NetworkPolicy
selectors and ports. Restore an authorized release or replica count after
identifying the cause. Verify the affected job reports `up = 1` and the
alert clears. Leave the monitoring endpoint private. Prometheus itself must
be running to evaluate this rule.

## Elevated HTTP server errors

**ApplicationHighServerErrorRate** uses HTTP 5xx responses over five
minutes for each Spring Boot service. It evaluates the ratio only at
20 or more requests and fires after three minutes above 5%. Inspect
`sum by (job, uri, status) (rate(http_server_requests_seconds_count{status=~"5.."}[5m]))`
and use the Loki log filter for the service to trace dependency errors.
Check `"${k[@]}" -n connectbridge-app get deploy,pods` and
`"${h[@]}" -n connectbridge-app history connectbridge-app`. If an application
rollout caused the errors, compare its image and settings to the prior
revision before an authorized rollback. Verify the error ratio at
representative traffic. Preserve authentication and input validation.

## Excessive HTTP latency

**ApplicationHighLatency** measures each service's p95 in seconds from
cumulative HTTP histogram buckets. It fires above one second for three
minutes with at least 20 requests over the last five minutes. Inspect
`histogram_quantile(0.95, sum by (job, le) (rate(http_server_requests_seconds_bucket{uri!~"/actuator(/.*)?"}[5m])))`
and break down by route if needed. Check app Pod events and Loki logs
for timeouts, retries, blocked downstream calls or connection pressure.
Use app Helm history when the timing shifts after a release. Restore the
known-good dependency or release through its approved procedure. Compare
the p95 again at representative request volume. Keep timeouts, retries
and resource limits bounded.

## Camel integration failures and retries

**CamelRouteFailures** detects at least five new failed exchanges for a
named order route in five minutes. **MiddlewareDependencyRetries** detects
at least five retry attempts for CRM or Inventory in five minutes. Each
condition must persist for two minutes. Query
`sum by (routeId) (increase(camel_exchanges_failed_total{routeId!=""}[5m]))`
and `sum by (dependency) (increase(connectbridge_dependency_retry_exhausted_total[5m]))`.
Check `"${k[@]}" -n connectbridge-app describe deploy middleware` and trace
the route in Loki. Separate expected business rejections from dependency,
identity or mapping failures before changing the service. Verify that
route failures and retry counts settle and the authorized business read
or transaction succeeds. Keep retries bounded and preserve idempotency.

## RabbitMQ business queue backlog

**RabbitMQBusinessQueueBacklog** watches only `billing.requests` and
`billing.results` in `/connectbridge`. A backlog above 20 ready messages
or zero consumers must persist for three minutes. Compare
`rabbitmq_detailed_queue_messages_ready{vhost="/connectbridge"}` with
`rabbitmq_detailed_queue_consumers{vhost="/connectbridge"}`.
Use `"${k[@]}" -n connectbridge-messaging exec deploy/rabbitmq -- rabbitmqctl -q list_consumers -p /connectbridge queue_name ack_required active`
and inspect Billing and Middleware logs in Loki. Check the consumer's
database and broker access, then restore the authorized consumer path.
Verify active manual-ack consumers and a falling backlog. Preserve broker
state, queue bindings and messages.

## Dead-letter queue activity

**RabbitMQDeadLetterMessages** detects ready messages in the two billing
dead-letter queues for at least two minutes. Query
`rabbitmq_detailed_queue_messages_ready{vhost="/connectbridge",queue=~"billing[.](requests|results)[.]dlq"}`.
Confirm counts using `rabbitmqctl list_queues -p /connectbridge name messages_ready`
in the `connectbridge-messaging` RabbitMQ Pod. Trace the failure in Loki
and inspect messages through the authenticated Middleware operations
API with an authorized operator. Correct the cause before seeking
approval for the audited replay procedure. Verify backlog and business
reconciliation after replay. Do not purge queues or send messages
solely to silence or trigger the alert.

## PostgreSQL exporter and connectivity

**PostgreSQLExporterConnectivity** means a reachable exporter reports
`pg_up = 0` or stopped publishing `pg_up` for one minute.
Compare `up{job=~"postgresql|identity-db"}` and
`pg_up{job=~"postgresql|identity-db"}`. A down exporter is handled by
**ScrapeTargetUnavailable**. Inspect `postgresql-exporter` or
`identity-db-exporter` in `connectbridge-metrics` using `kubectl describe`
and recent logs. Check Service endpoints for `postgresql` in
`connectbridge-data` or `identity-db` in `connectbridge-identity`.
Investigate SCRAM grants, network policy and Secret references without
printing credential values. After restoring the exporter or approved
configuration, verify both jobs report `up = 1` and `pg_up = 1`.
Leave databases running and preserve the monitoring role boundary.

## Prometheus storage and resource pressure

**PrometheusResidentMemoryHigh** measures process RSS above 300 MiB for
five minutes. Query `process_resident_memory_bytes{job="prometheus"}`,
`prometheus_tsdb_head_series`, and `prometheus_tsdb_storage_blocks_bytes`.
Check Prometheus Pod events, container working-set memory, and rule
health. Use `"${k[@]}" -n connectbridge-metrics get pvc prometheus-data`,
`df -h .` and `/proc/pressure/memory` to check local storage and memory.
Investigate growing series, expensive queries or a recent scrape change
before applying an authorized mitigation. Verify RSS recovers, rules
evaluate, and historical samples remain queryable. Existing telemetry
does not provide PVC free-byte, cgroup pressure or off-host availability
alerts. Preserve the claim and avoid changing storage or limits without
evidence and approval.

[Version-controlled rule expressions](../deployment/helm/connectbridge-metrics/files/alerts.yaml)
