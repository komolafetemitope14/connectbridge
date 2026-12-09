{{- define "connectbridge.config" -}}
{{- $root := .root -}}
{{- $name := .name -}}
{{- $keycloak := printf "http://keycloak.connectbridge-identity.svc.cluster.local:%v" $root.Values.workloads.keycloak.port -}}
{{- if eq $root.Values.profile "app" }}
SERVER_ADDRESS: "0.0.0.0"
SERVER_PORT: {{ .workload.port | quote }}
{{- if $root.Values.metrics.enabled }}
MANAGEMENT_SERVER_PORT: "9091"
MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE: "health,prometheus"
{{- end }}
TZ: UTC
LOG_LEVEL: INFO
CB_DB_URL: {{ printf "jdbc:postgresql://postgresql.connectbridge-data.svc.cluster.local:%v/cb_%s?connectTimeout=2&socketTimeout=5" $root.Values.workloads.postgresql.port $name | quote }}
CB_DB_USER: cb_{{ $name }}_app
CB_MIGRATION_USER: cb_{{ $name }}_migration
CONNECTBRIDGE_OIDC_ISSUER: {{ printf "%s/realms/connectbridge" $root.Values.keycloakFrontend | quote }}
CONNECTBRIDGE_OIDC_JWKS_HTTP_URL: {{ printf "%s/realms/connectbridge/protocol/openid-connect/certs" $keycloak | quote }}
{{- if has $name (list "billing" "middleware") }}
CB_MESSAGING_ENABLED: "true"
CB_RABBIT_HOST: rabbitmq.connectbridge-messaging.svc.cluster.local
CB_RABBIT_PORT: {{ $root.Values.workloads.rabbitmq.port | quote }}
{{- end }}
{{- if eq $name "middleware" }}
CONNECTBRIDGE_OIDC_TOKEN_HTTP_URL: {{ printf "%s/realms/connectbridge/protocol/openid-connect/token" $keycloak | quote }}
CB_CRM_URL: {{ printf "http://crm.connectbridge-app.svc.cluster.local:%v" $root.Values.workloads.crm.port | quote }}
CB_INVENTORY_URL: {{ printf "http://inventory.connectbridge-app.svc.cluster.local:%v" $root.Values.workloads.inventory.port | quote }}
CONNECTBRIDGE_REPLAY_AUDIT_PATH: /var/lib/connectbridge/audit/replay.ndjson
{{- end }}
{{- else if eq $name "keycloak" }}
KC_DB: postgres
KC_DB_URL: {{ printf "jdbc:postgresql://identity-db.connectbridge-identity.svc.cluster.local:%v/cb_identity" (index $root.Values.workloads "identity-db").port | quote }}
KC_DB_USERNAME: keycloak
KC_DB_POOL_MAX_SIZE: "10"
KC_BOOTSTRAP_ADMIN_USERNAME: local-bootstrap-admin
KC_HOSTNAME: {{ $root.Values.keycloakFrontend | quote }}
KC_HOSTNAME_BACKCHANNEL_DYNAMIC: "true"
KC_HTTP_ENABLED: "true"
KC_HTTP_PORT: {{ .workload.port | quote }}
KC_HEALTH_ENABLED: "true"
KC_METRICS_ENABLED: "true"
KC_CACHE: local
TZ: UTC
{{- else if has $name (list "postgresql" "identity-db") }}
POSTGRES_USER: {{ ternary "connectbridge_admin" "identity_db_admin" (eq $name "postgresql") }}
POSTGRES_DB: postgres
POSTGRES_INITDB_ARGS: "--locale=C.UTF-8 --encoding=UTF8 --auth-local=trust --auth-host=scram-sha-256"
PGPORT: {{ .workload.port | quote }}
TZ: UTC
{{- else if eq $name "rabbitmq" }}
RABBITMQ_NODENAME: rabbit@rabbitmq
RABBITMQ_NODE_PORT: {{ .workload.port | quote }}
RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS: "+S 2:2 +A 4"
RABBITMQ_CTL_ERL_ARGS: "+S 1:1 +A 2"
TZ: UTC
{{- else if eq $name "kong" }}
KONG_DATABASE: "off"
KONG_DECLARATIVE_CONFIG: /etc/kong/connectbridge.yaml
KONG_PREFIX: /kong-runtime
KONG_PROXY_LISTEN: {{ printf "0.0.0.0:%v" .workload.port | quote }}
KONG_ADMIN_LISTEN: "off"
KONG_ADMIN_GUI_LISTEN: "off"
KONG_STATUS_LISTEN: {{ ternary "0.0.0.0:8100" "127.0.0.1:8100" $root.Values.metrics.enabled | quote }}
KONG_CLUSTER_LISTEN: "off"
KONG_STREAM_LISTEN: "off"
KONG_PLUGINS: {{ ternary "rate-limiting,request-size-limiting,pre-function,prometheus" "rate-limiting,request-size-limiting,pre-function" $root.Values.metrics.enabled | quote }}
KONG_TRUSTED_IPS: ""
KONG_NGINX_HTTP_CLIENT_MAX_BODY_SIZE: 256k
KONG_NGINX_HTTP_CLIENT_BODY_TIMEOUT: 5s
KONG_NGINX_WORKER_PROCESSES: "1"
KONG_PROXY_ACCESS_LOG: "off"
TZ: UTC
{{- end }}
{{- end }}

{{- define "connectbridge.files" -}}
{{- if eq .name "postgresql" }}
10-connectbridge.sh: |
  {{- include "connectbridge.asset" (dict "root" .root "path" "10-connectbridge.sh") | nindent 2 }}
{{- else if eq .name "identity-db" }}
10-identity.sh: |
  {{- include "connectbridge.asset" (dict "root" .root "path" "10-identity.sh") | nindent 2 }}
{{- else if eq .name "keycloak" }}
health.sh: |
  {{- include "connectbridge.asset" (dict "root" .root "path" "keycloak-health.sh") | nindent 2 }}
{{- else if eq .name "rabbitmq" }}
90-connectbridge.conf: |
  {{- include "connectbridge.asset" (dict "root" .root "path" "rabbitmq.conf") | trimSuffix "\n" | nindent 2 }}
  prometheus.tcp.ip = {{ ternary "0.0.0.0" "127.0.0.1" .root.Values.metrics.enabled }}
{{- else if eq .name "kong" }}
connectbridge.yaml: |
  {{- $config := include "connectbridge.asset" (dict "root" .root "path" "kong.yaml") -}}
  {{- if not (contains "http://middleware:8080" $config) -}}
    {{- fail "Kong's canonical upstream changed; review the Kubernetes rewrite" -}}
  {{- end -}}
  {{- $upstream := printf "http://middleware.connectbridge-app.svc.cluster.local:%v" .root.Values.workloads.middleware.port -}}
  {{- $config = replace "http://middleware:8080" $upstream $config -}}
  {{- if .root.Values.metrics.enabled -}}
    {{- $document := fromYaml $config -}}
    {{- $plugin := dict "name" "prometheus" "config" (dict "status_code_metrics" true "latency_metrics" true "per_consumer" false) -}}
    {{- $_ := set $document "plugins" (append $document.plugins $plugin) -}}
    {{- toYaml $document | nindent 2 -}}
  {{- else -}}
    {{- $config | nindent 2 }}
  {{- end }}
{{- end }}
{{- end }}
