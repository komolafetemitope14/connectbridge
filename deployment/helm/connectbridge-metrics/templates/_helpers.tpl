{{- define "connectbridge.metrics.labels" -}}
app.kubernetes.io/name: {{ . }}
app.kubernetes.io/part-of: connectbridge-metrics
{{- end -}}

{{- define "connectbridge.metrics.security" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: [ALL]
{{- end -}}

{{- define "connectbridge.metrics.image" -}}
{{- $images := .root.Files.Get "files/images.json" | fromJson -}}
{{- $lock := index $images .name -}}
{{- $source := required (printf "Set the verified %s image lock" .name) $lock.source -}}
{{- if not (regexMatch "@sha256:[a-f0-9]{64}$" $source) -}}
{{- fail "Prometheus and exporter image locks must use immutable digests" -}}
{{- end -}}
{{- printf "docker.io/connectbridge-local/%s:lock-%s" .name ($source | splitList "@sha256:" | last) -}}
{{- end -}}

{{- define "connectbridge.metrics.peer" -}}
namespaceSelector:
  matchLabels:
    kubernetes.io/metadata.name: connectbridge-{{ .profile }}
podSelector:
  matchLabels:
    app.kubernetes.io/name: {{ .name }}
    app.kubernetes.io/part-of: connectbridge
{{- end -}}

{{- define "connectbridge.metrics.dns" -}}
to:
  - namespaceSelector:
      matchLabels:
        kubernetes.io/metadata.name: kube-system
    podSelector:
      matchLabels:
        k8s-app: kube-dns
ports:
  - {protocol: UDP, port: 53}
  - {protocol: TCP, port: 53}
{{- end -}}
