FROM postgres:18-alpine@sha256:0115267ab5a509022df9319c77be365cef335adb71556c75f60f5360ee247e71

# Use the distribution security updates. The entrypoint runs directly as postgres,
# so it does not need the upstream root-to-user transition helper.
RUN apk upgrade --no-cache && rm /usr/local/bin/gosu

USER 70:70
