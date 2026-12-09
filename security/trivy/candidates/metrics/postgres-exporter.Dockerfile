ARG BASE
FROM ${BASE}
COPY --chmod=0755 postgres_exporter /bin/postgres_exporter
USER 65534:65534
