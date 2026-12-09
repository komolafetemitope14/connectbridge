{{- define "connectbridge.probe" -}}
{{- if eq .root.Values.profile "app" }}
httpGet:
  path: /actuator/health/{{ ternary "readiness" "liveness" (eq .phase "ready") }}
  port: {{ ternary "metrics" "service" .root.Values.metrics.enabled }}
{{- else if has .name (list "postgresql" "identity-db") }}
exec:
  command: [/bin/sh, -ec, 'exec pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres']
{{- else if eq .name "rabbitmq" }}
  {{- if eq .phase "ready" }}
exec:
  command: ["rabbitmq-diagnostics", "-q", "check_local_alarms"]
  {{- else }}
tcpSocket:
  port: service
  {{- end }}
{{- else if eq .name "keycloak" }}
exec:
  command: ["bash", "/opt/connectbridge/health.sh", {{ ternary "live" "ready" (eq .phase "live") | quote }}]
{{- else if eq .name "kong" }}
exec:
  command:
    - bash
    - -ec
    - |
      exec 3<>/dev/tcp/127.0.0.1/8100
      printf 'GET {{ ternary "/status/ready" "/status" (eq .phase "ready") }} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' >&3
      read -r protocol status remainder <&3
      test "$status" = 200
{{- end }}
{{- end }}
