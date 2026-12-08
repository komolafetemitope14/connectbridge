FROM verified-base
USER 1000
# Match the build-time options in the public identity profile.
RUN /opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true --metrics-enabled=true
