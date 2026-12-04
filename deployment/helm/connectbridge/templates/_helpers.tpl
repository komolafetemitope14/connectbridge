{{- define "connectbridge.selector" -}}
app.kubernetes.io/name: {{ .name }}
app.kubernetes.io/part-of: connectbridge
{{- end }}

{{- define "connectbridge.metadata" -}}
name: {{ .name }}
namespace: {{ .root.Release.Namespace }}
labels:
  {{- include "connectbridge.selector" . | nindent 2 }}
  app.kubernetes.io/instance: {{ .root.Release.Name }}
  app.kubernetes.io/managed-by: {{ .root.Release.Service }}
{{- end }}

{{- define "connectbridge.asset" -}}
{{- required (printf "Missing chart file %s" .path) (.root.Files.Get (printf "files/%s" .path)) -}}
{{- end }}

{{- define "connectbridge.image" -}}
{{- $image := index .images (ternary "postgresql" .name (eq .name "identity-db")) -}}
{{- printf "docker.io/connectbridge-local/%s:lock-%s" (ternary "postgresql" .name (eq .name "identity-db")) (last (splitList ":" $image.source)) -}}
{{- end }}

{{- define "connectbridge.security" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: {{ .readOnly }}
capabilities:
  drop: ["ALL"]
{{- end }}

{{- define "connectbridge.peer" -}}
namespaceSelector:
  matchLabels:
    kubernetes.io/metadata.name: {{ index .namespaces .name }}
podSelector:
  matchLabels:
    {{- include "connectbridge.selector" . | nindent 4 }}
{{- end }}
