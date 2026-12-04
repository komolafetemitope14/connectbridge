{{- define "connectbridge.secretEnv" -}}
{{- $name := .name -}}
{{- $keys := list -}}
{{- if eq .root.Values.profile "app" -}}
  {{- $keys = list "CB_DB_PASSWORD" "CB_MIGRATION_PASSWORD" -}}
  {{- if has $name (list "billing" "middleware") -}}
    {{- $keys = append $keys "CB_RABBIT_PASSWORD" -}}
  {{- end -}}
  {{- if eq $name "middleware" -}}
    {{- $keys = concat $keys (list "CONNECTBRIDGE_CRM_CLIENT_SECRET" "CONNECTBRIDGE_INVENTORY_CLIENT_SECRET" "CONNECTBRIDGE_REPLAY_BROKER_PASSWORD") -}}
  {{- end -}}
{{- else if eq $name "postgresql" -}}
  {{- $keys = list "POSTGRES_PASSWORD" -}}
  {{- range list "CRM" "INVENTORY" "BILLING" "MIDDLEWARE" -}}
    {{- $keys = concat $keys (list (printf "CB_%s_APP_PASSWORD" .) (printf "CB_%s_MIGRATION_PASSWORD" .)) -}}
  {{- end -}}
{{- else if eq $name "identity-db" -}}
  {{- $keys = list "POSTGRES_PASSWORD" "KEYCLOAK_DB_PASSWORD" -}}
{{- else if eq $name "keycloak" -}}
  {{- $keys = list "KC_DB_PASSWORD" "KC_BOOTSTRAP_ADMIN_PASSWORD" -}}
{{- end -}}
{{- range $keys }}
- name: {{ . }}
  valueFrom:
    secretKeyRef:
      name: {{ $name }}-credentials
      key: {{ . }}
{{- end -}}
{{- end }}
