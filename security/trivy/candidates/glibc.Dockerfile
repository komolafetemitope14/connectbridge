FROM verified-base
USER root
ARG PACKAGE_PINS
RUN --mount=type=bind,from=glibc-packages,source=.,target=/tmp/glibc-packages \
    set -eu; \
    test "$(dpkg --print-architecture)" = amd64; \
    set -- $PACKAGE_PINS; \
    test "$#" -gt 0; \
    for pin do \
        name=${pin%%=*}; version=${pin#*=}; \
        installed=$(dpkg-query -W -f='${Version}' "$name"); \
        dpkg --compare-versions "$installed" lt "$version"; \
        package=$(find /tmp/glibc-packages -name "${name}_${version}_*.deb"); \
        test "$(dpkg-deb -f "$package" Package)" = "$name"; \
        test "$(dpkg-deb -f "$package" Version)" = "$version"; \
        set -- "$@" "$package"; shift; \
    done; \
    DEBIAN_FRONTEND=noninteractive dpkg --install "$@"; \
    for pin in $PACKAGE_PINS; do \
        test "$(dpkg-query -W -f='${Version}' "${pin%%=*}")" = "${pin#*=}"; \
    done; \
    test -z "$(dpkg --audit)"
ARG RUNTIME_USER
USER ${RUNTIME_USER}
