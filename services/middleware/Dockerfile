FROM eclipse-temurin:21-jre-noble@sha256:4a673699672c04b06a19246c9e8e9ddfc2ef1bfc92a9a0848700703029a4f28b

WORKDIR /app
COPY --chown=10001:10001 target/connectbridge-middleware-0.1.0-SNAPSHOT.jar application.jar
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=60.0", "-jar", "/app/application.jar"]
