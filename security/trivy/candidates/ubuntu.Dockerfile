FROM verified-base
USER root
ARG PACKAGE_PINS
RUN set -eu; \
    apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=20 update; \
    apt-get install -y --no-install-recommends --only-upgrade $PACKAGE_PINS; \
    for pin in $PACKAGE_PINS; do \
        test "$(dpkg-query -W -f='${Version}' "${pin%%=*}")" = "${pin#*=}"; \
    done; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*
ARG RUNTIME_USER
USER ${RUNTIME_USER}
