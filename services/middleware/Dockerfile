FROM eclipse-temurin:21-jre-noble@sha256:4a673699672c04b06a19246c9e8e9ddfc2ef1bfc92a9a0848700703029a4f28b

# Apply the Ubuntu Noble security updates to the pinned runtime.
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
      bsdutils=1:2.39.3-9ubuntu6.7 libblkid1=2.39.3-9ubuntu6.7 \
      libmount1=2.39.3-9ubuntu6.7 libsmartcols1=2.39.3-9ubuntu6.7 \
      libuuid1=2.39.3-9ubuntu6.7 mount=2.39.3-9ubuntu6.7 \
      util-linux=2.39.3-9ubuntu6.7 libsqlite3-0=3.45.1-1ubuntu2.12 && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --chown=10001:10001 target/connectbridge-middleware-0.1.0-SNAPSHOT.jar application.jar
RUN install -d -m 0700 -o 10001 -g 10001 /var/lib/connectbridge/audit
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=60.0", "-jar", "/app/application.jar"]
