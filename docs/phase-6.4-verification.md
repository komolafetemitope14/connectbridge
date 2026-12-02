# Phase 6.4 Application Foundation Verification

CRM, Inventory, Billing and Middleware each package the shared
`http-support` library inside their executable Spring Boot JAR.

## Runtime behavior

| Setting | Default | Override |
|---|---|---|
| Bind address | `127.0.0.1` | `SERVER_ADDRESS` |
| Port | CRM 8081, Inventory 8082, Billing 8083, Middleware 8084 | `SERVER_PORT` |
| Root logging level | `INFO` | `LOG_LEVEL` |
| Log service field | `connectbridge-<service>` | `SPRING_APPLICATION_NAME` |
| Shutdown policy | Graceful, 20 seconds per lifecycle phase | Spring Boot externalized configuration |

Spring Boot 4.1.3 binds the Logstash rename map using the quoted key
`"[@timestamp]"` to preserve the leading `@`. Its default Logstash
formatter uses the JVM time zone. The application uses Boot's JSON
members customizer to convert just this field to ISO 8601 UTC. [Spring Boot logging reference](https://docs.spring.io/spring-boot/reference/features/logging.html)

Console logs include `timestamp`, `service`, `level` and `message`.
Request logs include `correlationId` while the servlet MDC scope is
active. ConnectBridge request logging can be enabled with
`LOG_LEVEL=DEBUG`. Spring Web stays at INFO because its DEBUG output
can contain query strings and exception text. The console format
excludes stack traces.

The servlet filter accepts a single 1–128 character identifier using
ASCII letters, digits, hyphens, underscores and periods. An absent
header produces a UUID v4. Invalid or ambiguous headers produce an
HTTP 400 Problem Details response with a new UUID v4. The header and
problem body use the same identifier. The filter reuses the request
attribute on servlet redispatch and restores the preceding MDC value
on exit, including when downstream processing throws.

Framework and application errors use `application/problem+json`,
controlled titles and descriptions, and a request path without the
query string. For example, missing routes use `RESOURCE_NOT_FOUND`
and unexpected exceptions use `INTERNAL_ERROR`. MVC protocol headers
such as `Allow` are preserved. Business-specific error codes, outbound
HTTP propagation and message correlation will be exercised when
their producers and consumers exist. Connector-level failures that
occur before servlet dispatch are outside the application response
contract.

## Reproduce

Run from the repository root with Java 21 and Maven 3.9.12.

```sh
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
MAVEN_OPTS=-Xmx512m mvn -o -f services/pom.xml clean verify
python3 tests/reliability/verify-phase-6.4.py
```

Offline Maven requires dependencies already in the local repository.
Omit `-o` if Maven needs to download dependencies.
The Maven and packaged tests require permission to open loopback
sockets. The packaged test runs one JAR at a time. It uses ports
8081–8084 in default mode and a JVM-selected port in override mode.
It intentionally runs with `TZ=Africa/Lagos` and verifies UTC logs in
both modes. Test reports are under each module's
`target/surefire-reports`. Packaged logs are under
`services/target/phase-6.4-runtime`.

Mockito inline mocking uses the Boot-managed Mockito core JAR as an
explicit Surefire Java agent on Java 21. The dynamic self-attachment
warning disappeared. HotSpot still reported that bootstrap-classpath
instrumentation limits class-data sharing. [Mockito instrumentation guidance](https://javadoc.io/static/org.mockito/mockito-core/5.24.0/org.mockito/org/mockito/Mockito.html)

## Observed results

The final Java 21 Maven reactor passed 26 tests with zero failures,
errors or skips. Surefire reported 15 in HTTP support, eight in CRM,
and one each in Inventory, Billing and Middleware. The CRM HTTP
tests covered malformed requests, media types, missing routes,
unexpected exceptions and servlet error dispatch. A controlled
readiness change returned HTTP 503 while liveness stayed HTTP 200,
and readiness returned HTTP 200 after recovery.

| Check | Expected | Actual |
|---|---|---|
| Packaged default configuration | Bind on loopback ports 8081–8084 and expose health only | Passed in all four JARs |
| Packaged overrides | Bind on `127.0.0.2` with a runtime-selected port and use the overridden service name and DEBUG level | Passed in all four JARs |
| Health endpoints | Overall health, liveness and readiness return HTTP 200 and `UP` with health details hidden | Passed in all eight runs |
| HTTP correlation and Problem Details | Valid IDs round-trip, absent IDs generate UUIDs, invalid and duplicate IDs return safe HTTP 400, and missing routes return safe HTTP 404 | Passed in all four override runs |
| JSON logs | Required fields, all timestamps in UTC, safe correlated records and no synthetic invalid header or sensitive query values | Passed in all eight runs |
| Shutdown | A SIGTERM produces graceful shutdown start and completion and the process exits | Passed in all eight runs |

The JARs exercised application-only health. No application container
image was produced in this milestone. The SIGTERM checks used idle
servers.

Trivy 0.76.2 reported zero vulnerabilities in the Maven dependency
scan and in the Java archive scan, which listed 197 package records.
The source secret scan reported zero findings. The first archive
scan timed out during the Java index download. The archive scan
completed on retry with the downloaded index. Reports are under
`logs/phase-6.4-trivy-*.json`.
