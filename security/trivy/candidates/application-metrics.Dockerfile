FROM verified-base
COPY --from=application-jar --chown=10001:10001 /application.jar /app/application.jar
USER 10001:10001
