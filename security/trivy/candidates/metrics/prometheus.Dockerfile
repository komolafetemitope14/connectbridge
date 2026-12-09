ARG BASE
FROM ${BASE}
COPY --chmod=0755 prometheus /bin/prometheus
COPY --chmod=0755 promtool /bin/promtool
USER 65534:65534
