# syntax=docker/dockerfile:1
FROM quay.io/keycloak/keycloak:26.8.2@sha256:7e66a96e4739239070aeaf72e4c5decf0f7f682cfc725b9f7ea2b336eaba38b3 AS upstream

FROM registry.access.redhat.com/ubi9/ubi:9.9@sha256:7e9e550cff08de263c70e4808b5d93d3cc9efd371e23e5ef2700919896696609 AS rpm-update
COPY --from=upstream / /rootfs/
ADD --checksum=sha256:05db28a5bed8569e71f3a9259451c59f4c224238708e440ee7b93f06425d2529 https://cdn-ubi.redhat.com/content/public/ubi/dist/ubi9/9/x86_64/baseos/os/Packages/s/sqlite-libs-3.34.1-12.el9_9.x86_64.rpm /tmp/sqlite-libs.rpm
RUN rpmkeys --import /etc/pki/rpm-gpg/RPM-GPG-KEY-redhat-release && \
    rpmkeys --checksig /tmp/sqlite-libs.rpm && \
    rpm --root /rootfs -U /tmp/sqlite-libs.rpm && \
    test "$(rpm --root /rootfs -q sqlite-libs)" = sqlite-libs-3.34.1-12.el9_9.x86_64


FROM upstream
COPY --from=rpm-update /rootfs/usr/lib64/libsqlite3.so.0* /usr/lib64/
COPY --from=rpm-update /rootfs/usr/share/doc/sqlite-libs/ /usr/share/doc/sqlite-libs/
COPY --from=rpm-update /rootfs/var/lib/rpm/ /var/lib/rpm/
USER 1000
