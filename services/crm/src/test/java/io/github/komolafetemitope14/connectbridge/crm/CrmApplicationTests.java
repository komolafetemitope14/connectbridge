package io.github.komolafetemitope14.connectbridge.crm;

import org.junit.jupiter.api.BeforeEach;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

import jakarta.servlet.http.HttpServletResponse;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.ApplicationContext;
import org.springframework.context.annotation.Import;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.availability.AvailabilityChangeEvent;
import org.springframework.boot.availability.ReadinessState;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;

@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = {"server.address=127.0.0.1", "logging.level.root=DEBUG"}
)
@ExtendWith(OutputCaptureExtension.class)
@Import(CrmApplicationTests.Fixtures.class)
class CrmApplicationTests {
    @MockitoBean
    JwtDecoder jwtDecoder;

    @BeforeEach
    void configureTestIdentity() {
        org.mockito.Mockito.when(jwtDecoder.decode(org.mockito.ArgumentMatchers.anyString()))
                .thenAnswer(call -> switch (call.<String>getArgument(0)) {
                    case "regression-user" -> identity("regression-user", "client-a", java.util.List.of("customers-read"));
                    case "other-user" -> identity("other-user", "client-a", java.util.List.of("customers-read"));
                    case "other-client" -> identity("regression-user", "client-b", java.util.List.of("customers-read"));
                    case "unprivileged" -> identity("unprivileged", "client-a", java.util.List.of());
                    default -> throw new BadJwtException("Test token rejected");
                });
    }

    private static Jwt identity(String subject, String client, java.util.List<String> permissions) {
        return Jwt.withTokenValue(subject).header("alg", "RS256")
                .issuer("http://127.0.0.1:8090/realms/connectbridge").subject(subject)
                .claim("azp", client).claim("permissions", permissions).build();
    }


    private static final String CORRELATION_HEADER = "X-Correlation-ID";
    private static final String CORRELATION_ID = "crm-test.01";
    private static final String SENSITIVE_MARKER = "sensitive-test-marker";

    private final HttpClient client = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(3)).build();
    private final JsonMapper json = JsonMapper.builder().build();

    @LocalServerPort
    private int port;

    @Autowired
    private ApplicationContext context;

    @Test
    void contextLoads() {
    }

    @ParameterizedTest
    @CsvSource({"CUST-001,ACTIVE", "CUST-002,INACTIVE"})
    void retrievesSimulatedCustomers(String customerId, String status) throws Exception {
        var response = send(request("/api/v1/customers/" + customerId).GET().build());
        assertThat(response.statusCode()).isEqualTo(200);
        var body = json.readTree(response.body());
        assertThat(body.path("customerId").asString()).isEqualTo(customerId);
        assertThat(body.path("status").asString()).isEqualTo(status);
        assertThat(body.path("name").asString()).isNotBlank();
    }

    @ParameterizedTest
    @CsvSource({"unknown,404,RESOURCE_NOT_FOUND", "invalid!id,400,VALIDATION_ERROR"})
    void rejectsMissingOrInvalidCustomers(String id, int status, String code) throws Exception {
        String path = "/api/v1/customers/" + id;
        assertProblem(send(request(path).GET().build()), path, status, code);
    }

    @Test
    void readinessCanRefuseTrafficWhileLivenessRemainsUp() throws Exception {
        AvailabilityChangeEvent.publish(context, ReadinessState.REFUSING_TRAFFIC);
        try {
            assertHealth("/actuator/health/readiness", 503, "OUT_OF_SERVICE");
            assertHealth("/actuator/health/liveness", 200, "UP");
        } finally {
            AvailabilityChangeEvent.publish(context, ReadinessState.ACCEPTING_TRAFFIC);
        }
        assertHealth("/actuator/health/readiness", 200, "UP");
    }

    @ParameterizedTest
    @CsvSource({
        "/missing,404,RESOURCE_NOT_FOUND",
        "/test/unexpected,500,INTERNAL_ERROR",
        "/test/servlet-error,400,VALIDATION_ERROR"
    })
    void returnsSafeProblemsFromMvcAndServletErrors(String path, int status, String code,
            CapturedOutput output) throws Exception {
        var request = request(path + "?token=" + SENSITIVE_MARKER)
                .header("Accept", "text/html").GET().build();
        assertProblem(send(request), path, status, code);
        assertThat(output.getAll()).doesNotContain(SENSITIVE_MARKER);
    }

    @Test
    void preservesAllowHeaderForUnsupportedMethod() throws Exception {
        var response = send(request("/test/body").GET().build());
        assertProblem(response, "/test/body", 405, "METHOD_NOT_ALLOWED");
        assertThat(response.headers().firstValue("Allow")).hasValueSatisfying(
                value -> assertThat(value).contains("POST"));
    }

    @ParameterizedTest
    @CsvSource({"application/json,400,VALIDATION_ERROR", "text/plain,415,UNSUPPORTED_MEDIA_TYPE"})
    void normalizesMalformedAndUnsupportedBodies(String mediaType, int status, String code,
            CapturedOutput output) throws Exception {
        var request = request("/test/body").header("Content-Type", mediaType)
                .POST(HttpRequest.BodyPublishers.ofString("{invalid:" + SENSITIVE_MARKER)).build();
        assertProblem(send(request), "/test/body", status, code);
        assertThat(output.getAll()).doesNotContain(SENSITIVE_MARKER);
    }

    private HttpRequest.Builder request(String path) {
        return HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(5)).header(CORRELATION_HEADER, CORRELATION_ID)
                .header("Authorization", "Bearer regression-user");
    }

    private HttpResponse<String> send(HttpRequest request) throws IOException, InterruptedException {
        return client.send(request, HttpResponse.BodyHandlers.ofString());
    }

    private void assertHealth(String path, int status, String health) throws Exception {
        var response = send(request(path).GET().build());
        assertThat(response.statusCode()).isEqualTo(status);
        assertThat(response.headers().allValues(CORRELATION_HEADER)).containsExactly(CORRELATION_ID);
        assertThat(json.readTree(response.body()).path("status").asString()).isEqualTo(health);
    }

    private void assertProblem(HttpResponse<String> response, String path, int status, String code) {
        assertThat(response.statusCode()).isEqualTo(status);
        assertThat(response.headers().firstValue("Content-Type")).contains("application/problem+json");
        assertThat(response.headers().allValues(CORRELATION_HEADER)).containsExactly(CORRELATION_ID);
        assertThat(response.body()).doesNotContain(SENSITIVE_MARKER, "stackTrace", "IllegalStateException");
        var problem = json.readTree(response.body());
        assertThat(problem.path("type").asString()).startsWith("urn:connectbridge:problem:");
        assertThat(problem.path("title").asString()).isNotBlank();
        assertThat(problem.path("status").asInt()).isEqualTo(status);
        assertThat(problem.path("detail").asString()).isNotBlank();
        assertThat(problem.path("instance").asString()).isEqualTo(path);
        assertThat(problem.path("errorCode").asString()).isEqualTo(code);
        assertThat(problem.path("correlationId").asString()).isEqualTo(CORRELATION_ID);
    }

    @TestConfiguration(proxyBeanMethods = false)
    @Import(FailureEndpoints.class)
    static class Fixtures {
        @org.springframework.context.annotation.Bean
        @org.springframework.core.annotation.Order(0)
        org.springframework.security.web.SecurityFilterChain fixtureChain(
                org.springframework.security.config.annotation.web.builders.HttpSecurity http) throws Exception {
            return http.securityMatcher("/test/**", "/missing")
                    .csrf(org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer::disable)
                    .authorizeHttpRequests(authorize -> authorize.anyRequest().authenticated())
                    .oauth2ResourceServer(server -> server.jwt(org.springframework.security.config.Customizer.withDefaults()))
                    .build();
        }
    }

    @RestController
    static class FailureEndpoints {

        @GetMapping("/test/unexpected")
        void unexpected() {
            throw new IllegalStateException(SENSITIVE_MARKER);
        }

        @GetMapping("/test/servlet-error")
        void servletError(HttpServletResponse response) throws IOException {
            response.sendError(400, SENSITIVE_MARKER);
        }

        @PostMapping(path = "/test/body", consumes = "application/json")
        void body(@RequestBody Payload payload) {
        }
    }

    record Payload(String value) {
    }
}
