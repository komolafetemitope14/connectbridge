package io.github.komolafetemitope14.connectbridge.middleware;

import org.junit.jupiter.api.BeforeEach;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.apache.camel.CamelContext;
import org.apache.camel.ProducerTemplate;
import org.apache.camel.ServiceStatus;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.web.server.LocalManagementPort;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doCallRealMethod;
import static org.mockito.Mockito.doThrow;
import org.springframework.boot.test.context.SpringBootTest;

@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = {"server.address=127.0.0.1",
            "management.server.address=127.0.0.1", "management.endpoints.web.exposure.include=health,prometheus"}
)
class MiddlewareApplicationTests {
    @MockitoBean
    JwtDecoder jwtDecoder;

    @BeforeEach
    void configureTestIdentity() {
        org.mockito.Mockito.when(jwtDecoder.decode(org.mockito.ArgumentMatchers.anyString()))
                .thenAnswer(call -> switch (call.<String>getArgument(0)) {
                    case "regression-user" -> identity("regression-user", "client-a", java.util.List.of("orders-submit", "orders-read-own"));
                    case "other-user" -> identity("other-user", "client-a", java.util.List.of("orders-submit", "orders-read-own"));
                    case "other-client" -> identity("regression-user", "client-b", java.util.List.of("orders-submit", "orders-read-own"));
                    case "unprivileged" -> identity("unprivileged", "client-a", java.util.List.of());
                    default -> throw new BadJwtException("Test token rejected");
                });
    }

    private static Jwt identity(String subject, String client, java.util.List<String> permissions) {
        return Jwt.withTokenValue(subject).header("alg", "RS256")
                .issuer("http://127.0.0.1:8090/realms/connectbridge").subject(subject)
                .claim("azp", client).claim("permissions", permissions).build();
    }


    @Test
    void contextLoads() {
    }

    private static final String CORRELATION = "X-Correlation-ID";
    private static final String REQUEST = """
            {"customerId":"CUST-001","items":[{"productId":"PROD-002","quantity":2},
                                              {"productId":"PROD-001","quantity":1}]}
            """;
    private static final String SINGLE = """
            {"customerId":"CUST-001","items":[{"productId":"PROD-001","quantity":2}]}
            """;
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final AtomicReference<Behavior> BEHAVIOR = new AtomicReference<>(Behavior.NORMAL);
    private static final ConcurrentLinkedQueue<String> DEPENDENCY_CALLS = new ConcurrentLinkedQueue<>();

    private static final java.util.concurrent.ExecutorService STUB_EXECUTOR = Executors.newVirtualThreadPerTaskExecutor();
    private static final HttpServer STUB = startStub();

    enum Behavior { NORMAL, SLOW_INVENTORY, UNAVAILABLE, MALFORMED, MAX_PRICE, RECOVER_INVENTORY, RETRY_AFTER, RETRY_AFTER_RECOVER, FORBIDDEN }

    @Autowired JdbcClient jdbc;
    @Autowired BillingResultHandler results;
    @MockitoSpyBean OrderRepository repository;
    @LocalServerPort int port;
    @LocalManagementPort int managementPort;
    private final HttpClient client = HttpClient.newHttpClient();

    @Autowired CamelContext camel;
    @Autowired ProducerTemplate producer;
    @Autowired OrderIntegration integration;

    @Test
    void startsRoutesAndCanStopAndRestartTheTranslator() throws Exception {
        assertThat(camel.getVersion()).isEqualTo("4.22.3");
        assertThat(camel.getRoutes()).extracting(org.apache.camel.Route::getId).containsExactlyInAnyOrder(
                "order-enrichment", "crm-eligibility", "inventory-availability",
                "priced-order-json-to-xml", "priced-order-xml-to-json");
        var controller = camel.getRouteController();
        for (var route : camel.getRoutes()) {
            assertThat(controller.getRouteStatus(route.getId())).isEqualTo(ServiceStatus.Started);
        }
        controller.stopRoute("priced-order-xml-to-json");
        try {
            assertThat(controller.getRouteStatus("priced-order-xml-to-json")).isEqualTo(ServiceStatus.Stopped);
        } finally {
            controller.startRoute("priced-order-xml-to-json");
        }
        assertThat(controller.getRouteStatus("priced-order-xml-to-json")).isEqualTo(ServiceStatus.Started);
    }

    @Test
    void camelTranslatesAndPreservesDecimalAmounts() {
        String input = """
                {"customerId":"CUST-001","currency":"USD",
                 "items":[{"productId":"PROD-002","quantity":2,"unitPrice":12.35}]}
                """;
        var xml = camelExchange(OrderRoutes.JSON_TO_XML, input);
        assertThat(xml.getException()).isNull();
        String contents = new String((byte[]) xml.getMessage().getBody(), StandardCharsets.UTF_8);
        assertThat(contents).contains("version=\"1\"", "unitPrice=\"12.35\"");
        var json = camelExchange(OrderRoutes.XML_TO_JSON, contents);
        assertThat(json.getException()).isNull();
        assertThat(JSON.readTree((byte[]) json.getMessage().getBody())).isEqualTo(JSON.readTree(input));
    }

    @ParameterizedTest
    @CsvSource(value = {
        "xml|<pricedOrder",
        "xml|<!DOCTYPE pricedOrder SYSTEM 'urn:connectbridge:test:forbidden-dtd'><pricedOrder/>",
        "xml|<pricedOrder version='1' customerId='CUST-001' currency='USD'><item productId='PROD-001' quantity='0' unitPrice='12.35'/></pricedOrder>",
        "xml|<pricedOrder version='1' customerId='CUST-001' currency='USD'><item productId='PROD-001' quantity='1' unitPrice='12.351'/></pricedOrder>",
        "json|{bad",
        "json|{}"
    }, delimiter = '|')
    void rejectsMalformedUnsafeAndInvalidCanonicalMessages(String format, String payload) {
        var exchange = camelExchange(format.equals("xml") ? OrderRoutes.XML_TO_JSON : OrderRoutes.JSON_TO_XML, payload);
        assertThat(exchange.getException())
                .isInstanceOf(io.github.komolafetemitope14.connectbridge.http.ApiFailure.class);
        assertThat(exchange.getException()).hasMessage("VALIDATION_ERROR");
    }

    @Test
    void recoversByRetryingInventoryOnlyWithTheSameCorrelation() throws Exception {
        String correlation = key();
        BEHAVIOR.set(Behavior.RECOVER_INVENTORY);
        try {
            assertThat(submit(SINGLE, key(), correlation).statusCode()).isEqualTo(202);
            assertThat(calls("crm", correlation)).isEqualTo(1);
            assertThat(calls("inventory", correlation)).isEqualTo(2);
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }
    }

    @Test
    void exportsHttpCamelAndRetryMetricsOnTheManagementPort() throws Exception {
        String correlation = key();
        BEHAVIOR.set(Behavior.RECOVER_INVENTORY);
        try {
            assertThat(submit(SINGLE, key(), correlation).statusCode()).isEqualTo(202);
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }

        String path = "/actuator/prometheus";
        var metrics = client.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + managementPort + path))
                .GET().build(), HttpResponse.BodyHandlers.ofString());
        assertThat(metrics.statusCode()).isEqualTo(200);
        assertThat(metrics.body()).contains("http_server_requests_seconds_count", "camel_exchanges",
                "order-enrichment", "connectbridge_dependency_retry_attempts_total",
                "connectbridge_dependency_retry_exhausted_total", "dependency=\"inventory\"")
                .doesNotContain(correlation, "CUST-001", "PROD-001");
        var businessPort = client.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .GET().build(), HttpResponse.BodyHandlers.discarding());
        assertThat(businessPort.statusCode()).isEqualTo(401);
    }

    @ParameterizedTest
    @CsvSource({"UNAVAILABLE,4,503,DEPENDENCY_UNAVAILABLE",
            "RETRY_AFTER,1,503,DEPENDENCY_UNAVAILABLE", "FORBIDDEN,1,503,DEPENDENCY_CONFIGURATION_ERROR"})
    void retriesOnlyTransientCallsWithEnoughTime(Behavior behavior, int attempts, int status, String code)
            throws Exception {
        String correlation = key();
        BEHAVIOR.set(behavior);
        try {
            assertProblem(submit(SINGLE, key(), correlation), status, code, correlation);
            assertThat(calls("crm", correlation)).isEqualTo(attempts);
            assertThat(calls("inventory", correlation)).isZero();
            assertThat(orderCount(correlation)).isZero();
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }
    }

    @Test
    void stopsTimeoutRetriesBeforeTheSharedDeadlineCannotFitAnotherAttempt() throws Exception {
        String correlation = key();
        BEHAVIOR.set(Behavior.SLOW_INVENTORY);
        try {
            assertProblem(submit(SINGLE, key(), correlation), 504, "DEPENDENCY_TIMEOUT", correlation);
            assertThat(calls("crm", correlation)).isEqualTo(1);
            assertThat(calls("inventory", correlation)).isBetween(2L, 3L);
            assertThat(orderCount(correlation)).isZero();
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }
    }

    @Test
    void waitsForRetryAfterWhenItFitsTheDeadline() throws Exception {
        String correlation = key();
        BEHAVIOR.set(Behavior.RETRY_AFTER_RECOVER);
        long started = System.nanoTime();
        try {
            assertThat(submit(SINGLE, key(), correlation).statusCode()).isEqualTo(202);
            assertThat(Duration.ofNanos(System.nanoTime() - started)).isGreaterThanOrEqualTo(Duration.ofSeconds(1));
            assertThat(calls("crm", correlation)).isEqualTo(2);
            assertThat(calls("inventory", correlation)).isEqualTo(1);
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }
    }

    @Test
    void concurrentRouteCallsKeepCorrelationAndRestoreTheCallingThreads() throws Exception {
        var request = new OrderRequest("CUST-001", List.of(new OrderRequest.Item("PROD-001", 2)));
        var inactive = new OrderRequest("CUST-002", request.items());
        String firstId = key();
        String secondId = key();
        try (var pool = Executors.newFixedThreadPool(2)) {
            var first = pool.submit(() -> {
                org.slf4j.MDC.put("correlationId", "outer-request");
                try {
                    assertThat(integration.price(request, firstId).items().getFirst().quantity()).isEqualTo(2);
                    assertThat(org.slf4j.MDC.get("correlationId")).isEqualTo("outer-request");
                } finally {
                    org.slf4j.MDC.remove("correlationId");
                }
            });
            var second = pool.submit(() -> {
                assertThatThrownBy(() -> integration.price(inactive, secondId)).hasMessage("CUSTOMER_INACTIVE");
                assertThat(org.slf4j.MDC.get("correlationId")).isNull();
            });
            first.get(8, TimeUnit.SECONDS);
            second.get(8, TimeUnit.SECONDS);
        }
        assertThat(calls("crm", firstId)).isEqualTo(1);
        assertThat(calls("inventory", firstId)).isEqualTo(1);
        assertThat(calls("crm", secondId)).isEqualTo(1);
        assertThat(calls("inventory", secondId)).isZero();
    }

    private org.apache.camel.Exchange camelExchange(String endpoint, String payload) {
        return producer.send(endpoint, exchange -> exchange.getMessage().setBody(payload.getBytes(StandardCharsets.UTF_8)));
    }

    private static long calls(String endpoint, String correlation) {
        return DEPENDENCY_CALLS.stream().filter((endpoint + ":" + correlation)::equals).count();
    }

    private static int availableManagementPort() {
        try (var socket = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
            return socket.getLocalPort();
        } catch (IOException ex) {
            throw new UncheckedIOException(ex);
        }
    }

    @DynamicPropertySource
    static void configureStubs(DynamicPropertyRegistry properties) {
        int managementPort = availableManagementPort();
        properties.add("management.server.port", () -> managementPort);
        properties.add("connectbridge.dependencies.token-url", () -> stubUrl() + "/token");
        properties.add("CONNECTBRIDGE_CRM_CLIENT_SECRET", () -> "test-crm");
        properties.add("CONNECTBRIDGE_INVENTORY_CLIENT_SECRET", () -> "test-inventory");
        properties.add("connectbridge.dependencies.crm-url", MiddlewareApplicationTests::stubUrl);
        properties.add("connectbridge.dependencies.inventory-url", MiddlewareApplicationTests::stubUrl);
        properties.add("connectbridge.dependencies.response-timeout", () -> "800ms");
    }

    @AfterAll
    static void stopStub() {
        STUB.stop(0);
        STUB_EXECUTOR.shutdownNow();
    }

    @Test
    void acceptsWithAuthoritativePricesAndPreservesOriginalReplay() throws Exception {
        String key = key();
        String original = "original-" + key;
        var first = submit(REQUEST, key, original);
        assertThat(first.statusCode()).isEqualTo(202);
        assertThat(first.headers().allValues(CORRELATION)).containsExactly(original);
        assertThat(DEPENDENCY_CALLS).contains("crm:" + original, "inventory:" + original);
        String orderId = body(first).get("orderId").asString();
        String location = first.headers().firstValue("Location").orElseThrow();
        assertThat(location).isEqualTo("/api/v1/orders/" + orderId);

        var status = get(location);
        assertThat(status.statusCode()).isEqualTo(200);
        var order = body(status);
        assertThat(order.get("status").asString()).isEqualTo("PENDING_BILLING");
        assertThat(order.get("invoiceId").isNull()).isTrue();
        assertThat(order.get("totalAmount").decimalValue()).isEqualByComparingTo("49.70");
        assertThat(order.get("updatedAt").asString()).endsWith("Z");
        assertThat(pendingOutbox(orderId)).isEqualTo(1);
        assertThat(jdbc.sql("SELECT correlation_id FROM outbox_events WHERE aggregate_id = :id")
                .param("id", orderId).query(String.class).single()).isEqualTo(original);

        String retry = "retry-" + key;
        var duplicate = submit("""
                {"items":[{"quantity":1,"productId":"PROD-001"},{"quantity":2,"productId":"PROD-002"}],
                 "customerId":"CUST-001"}
                """, key, retry);
        assertThat(duplicate.statusCode()).isEqualTo(202);
        assertThat(duplicate.headers().allValues(CORRELATION)).containsExactly(retry);
        assertThat(body(duplicate)).isEqualTo(body(first));
        assertThat(duplicate.headers().firstValue("Location")).hasValue(location);
        assertThat(DEPENDENCY_CALLS).doesNotContain("crm:" + retry, "inventory:" + retry);
        assertProblem(submit(SINGLE, key, retry), 409, "IDEMPOTENCY_CONFLICT", retry);
        assertThat(get("/api/v1/orders/unknown-order").statusCode()).isEqualTo(404);
    }

    @Test
    void concurrentSubmissionsCommitOneOrderAndOutbox() throws Exception {
        String key = key();
        var first = client.sendAsync(post(SINGLE, key, "parallel-a-" + key), HttpResponse.BodyHandlers.ofString());
        var second = client.sendAsync(post(SINGLE, key, "parallel-b-" + key), HttpResponse.BodyHandlers.ofString());
        var a = first.get(10, TimeUnit.SECONDS);
        var b = second.get(10, TimeUnit.SECONDS);
        assertThat(a.statusCode()).isEqualTo(202);
        assertThat(b.statusCode()).isEqualTo(202);
        assertThat(body(a)).isEqualTo(body(b));
        String id = body(a).get("orderId").asString();
        assertThat(pendingOutbox(id)).isEqualTo(1);
        assertThat(jdbc.sql("SELECT count(*) FROM orders WHERE correlation_id IN (:correlations)")
                .param("correlations", List.of("parallel-a-" + key, "parallel-b-" + key))
                .query(Integer.class).single()).isEqualTo(1);
    }

    @ParameterizedTest
    @CsvSource({"CUST-002,PROD-001,422,CUSTOMER_INACTIVE",
                "missing,PROD-001,404,RESOURCE_NOT_FOUND",
                "CUST-001,missing,422,INSUFFICIENT_INVENTORY"})
    void rejectsBusinessFailures(String customer, String product, int status, String code) throws Exception {
        String correlation = key();
        String request = SINGLE.replace("CUST-001", customer).replace("PROD-001", product);
        assertProblem(submit(request, key(), correlation), status, code, correlation);
        assertThat(orderCount(correlation)).isZero();
    }

    @ParameterizedTest
    @ValueSource(strings = {"{}", "{\"customerId\":\"CUST-001\",\"items\":[null]}",
        "{\"customerId\":\"CUST-001\",\"items\":[{\"productId\":\"A\",\"quantity\":1},"
            + "{\"productId\":\"A\",\"quantity\":2}]}"})
    void rejectsInvalidShapes(String request) throws Exception {
        String correlation = key();
        assertProblem(submit(request, key(), correlation), 400, "VALIDATION_ERROR", correlation);
        assertThat(DEPENDENCY_CALLS).doesNotContain("crm:" + correlation);
    }

    @Test
    void rejectsMissingAndAmbiguousIdempotencyKeys() throws Exception {
        String correlation = key();
        assertProblem(submit(SINGLE, null, correlation), 400, "VALIDATION_ERROR", correlation);
        assertProblem(submit(SINGLE, "one,two", correlation), 400, "VALIDATION_ERROR", correlation);
        var duplicate = base("/api/v1/orders").header(CORRELATION, correlation)
                .header("Idempotency-Key", "same").header("Idempotency-Key", "same")
                .header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(SINGLE)).build();
        assertProblem(client.send(duplicate, HttpResponse.BodyHandlers.ofString()), 400, "VALIDATION_ERROR", correlation);
    }

    @ParameterizedTest
    @CsvSource({"SLOW_INVENTORY,504,DEPENDENCY_TIMEOUT","UNAVAILABLE,503,DEPENDENCY_UNAVAILABLE",
                "MALFORMED,503,DEPENDENCY_CONFIGURATION_ERROR","MAX_PRICE,400,VALIDATION_ERROR"})
    void handlesDependencyFailureOrMonetaryOverflow(Behavior mode, int status, String code) throws Exception {
        String correlation = key();
        BEHAVIOR.set(mode);
        try {
            assertProblem(submit(SINGLE, key(), correlation), status, code, correlation);
            assertThat(orderCount(correlation)).isZero();
        } finally {
            BEHAVIOR.set(Behavior.NORMAL);
        }
    }

    @Test
    void rollsBackUnsuccessfulAcceptanceAndAllowsRetry() throws Exception {
        String correlation = key();
        String key = key();
        doThrow(new IllegalStateException("sensitive-test-marker")).when(repository)
                .enqueueBilling(any(), anyString());
        assertProblem(submit(SINGLE, key, correlation), 500, "INTERNAL_ERROR", correlation);
        assertThat(orderCount(correlation)).isZero();
        assertThat(repository.replay(OrderController.scope(identity("regression-user", "client-a", List.of())), key)).isEmpty();
        doCallRealMethod().when(repository).enqueueBilling(any(), anyString());
        var retry = submit(SINGLE, key, correlation);
        assertThat(retry.statusCode()).isEqualTo(202);
        assertThat(pendingOutbox(body(retry).get("orderId").asString())).isEqualTo(1);
    }

    @Test
    void persistsTerminalTransitionsAndRejectsConflicts() throws Exception {
        String correlation = key();
        var accepted = submit(SINGLE, key(), correlation);
        assertThat(accepted.statusCode()).isEqualTo(202);
        String id = body(accepted).get("orderId").asString();
        var applied = result(id, correlation, "BillingCompleted", "INV-" + key(), null);
        assertThat(results.apply(applied)).isEqualTo(BillingResultHandler.Outcome.APPLIED);
        assertThat(results.apply(applied)).isEqualTo(BillingResultHandler.Outcome.ALREADY_PROCESSED);
        var conflict = result(id, correlation, "BillingFailed", null, "BILLING_REJECTED");
        assertThatThrownBy(() -> results.apply(conflict)).isInstanceOf(IllegalStateException.class);
        assertThat(processed(conflict.eventId())).isZero();
        assertThat(body(get("/api/v1/orders/" + id)).get("status").asString()).isEqualTo("COMPLETED");
        assertThat(jdbc.sql("SELECT count(*) FROM audit_events WHERE order_id = :id AND action = 'BILLING_RESULT'")
                .param("id", id).query(Integer.class).single()).isEqualTo(1);
    }

    @Test
    void rollsBackBillingResultWhenAuditWriteFails() throws Exception {
        String correlation = key();
        var accepted = submit(SINGLE, key(), correlation);
        assertThat(accepted.statusCode()).isEqualTo(202);
        String id = body(accepted).get("orderId").asString();
        var failed = result(id, correlation, "BillingFailed", null, "BILLING_REJECTED");
        doThrow(new IllegalStateException("Injected audit failure")).when(repository)
                .audit(eq(id), anyString(), eq("BILLING_RESULT"), anyString(), anyString(), any());
        assertThatThrownBy(() -> results.apply(failed)).isInstanceOf(IllegalStateException.class);
        assertThat(processed(failed.eventId())).isZero();
        assertThat(body(get("/api/v1/orders/" + id)).get("status").asString()).isEqualTo("PENDING_BILLING");
    }

    @Test
    void appliesValidatedTerminalRejection() throws Exception {
        String correlation = key();
        var accepted = submit(SINGLE, key(), correlation);
        assertThat(accepted.statusCode()).isEqualTo(202);
        String id = body(accepted).get("orderId").asString();
        var failed = result(id, correlation, "BillingFailed", null, "BILLING_REJECTED");
        assertThat(results.apply(failed)).isEqualTo(BillingResultHandler.Outcome.APPLIED);
        assertThat(body(get("/api/v1/orders/" + id)).get("status").asString()).isEqualTo("FAILED");
    }

    private int processed(UUID id) {
        return jdbc.sql("SELECT count(*) FROM processed_messages WHERE event_id = :id")
                .param("id", id).query(Integer.class).single();
    }

    private int orderCount(String correlation) {
        return jdbc.sql("SELECT count(*) FROM orders WHERE correlation_id = :correlation")
                .param("correlation", correlation).query(Integer.class).single();
    }

    private int pendingOutbox(String id) {
        return jdbc.sql("""
                SELECT count(*) FROM outbox_events WHERE aggregate_id = :id AND event_type = 'BillingRequested'
                  AND publication_status = 'PENDING' AND payload->>'orderId' = :id
                """).param("id", id).query(Integer.class).single();
    }

    private BillingResult result(String orderId, String correlation, String type, String invoiceId, String code) {
        return new BillingResult(UUID.randomUUID(), type, 1, correlation, orderId, Instant.now(),
                new BillingResult.Payload(orderId, invoiceId, code));
    }

    private HttpResponse<String> submit(String request, String key, String correlation) throws Exception {
        return client.send(post(request, key, correlation), HttpResponse.BodyHandlers.ofString());
    }

    private HttpRequest post(String request, String key, String correlation) {
        var builder = base("/api/v1/orders").header(CORRELATION, correlation)
                .header("Content-Type", "application/json");
        if (key != null) {
            builder.header("Idempotency-Key", key);
        }
        return builder.POST(HttpRequest.BodyPublishers.ofString(request)).build();
    }

    private HttpResponse<String> get(String path) throws Exception {
        return client.send(base(path).GET().build(), HttpResponse.BodyHandlers.ofString());
    }

    @Test
    void authenticatesRequestsAndSeparatesReadAndIdempotencyScopes() throws Exception {
        var path = "/api/v1/orders";
        var missingToken = client.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .header(CORRELATION, "security-check").GET().build(), HttpResponse.BodyHandlers.ofString());
        assertProblem(missingToken, 401, "AUTHENTICATION_REQUIRED", "security-check");
        assertThat(missingToken.headers().firstValue("WWW-Authenticate")).contains("Bearer");
        var invalid = client.send(base(path).setHeader("Authorization", "Bearer invalid")
                .header(CORRELATION, "security-check").GET().build(), HttpResponse.BodyHandlers.ofString());
        assertProblem(invalid, 401, "AUTHENTICATION_REQUIRED", "security-check");
        assertThat(invalid.headers().firstValue("WWW-Authenticate")).contains("Bearer error=\"invalid_token\"");

        String key = key();
        var accepted = submit(SINGLE, key, "security-owner");
        assertThat(accepted.statusCode()).isEqualTo(202);
        String orderId = body(accepted).path("orderId").asString();
        for (String token : List.of("other-user", "other-client")) {
            var hidden = client.send(base(path + "/" + orderId).setHeader("Authorization", "Bearer " + token)
                    .GET().build(), HttpResponse.BodyHandlers.ofString());
            assertThat(hidden.statusCode()).isEqualTo(404);
            var distinct = client.send(base(path).setHeader("Authorization", "Bearer " + token)
                    .header("Content-Type", "application/json").header("Idempotency-Key", key)
                    .POST(HttpRequest.BodyPublishers.ofString(SINGLE)).build(), HttpResponse.BodyHandlers.ofString());
            assertThat(distinct.statusCode()).isEqualTo(202);
            assertThat(body(distinct).path("orderId").asString()).isNotEqualTo(orderId);
        }
        var denied = client.send(base("/api/v1/operations/dead-letters/requests/replay")
                .header(CORRELATION, "security-check").POST(HttpRequest.BodyPublishers.noBody()).build(),
                HttpResponse.BodyHandlers.ofString());
        assertProblem(denied, 403, "ACCESS_DENIED", "security-check");
        assertThat(denied.headers().firstValue("WWW-Authenticate")).contains("Bearer error=\"insufficient_scope\"");
    }

    private HttpRequest.Builder base(String path) {
        return HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(8)).header("Authorization", "Bearer regression-user");
    }

    private static String key() {
        return UUID.randomUUID().toString();
    }

    private static JsonNode body(HttpResponse<String> response) {
        return JSON.readTree(response.body());
    }

    private static void assertProblem(HttpResponse<String> response, int status, String code, String correlation) {
        assertThat(response.statusCode()).isEqualTo(status);
        assertThat(response.headers().firstValue("Content-Type")).hasValue("application/problem+json");
        assertThat(response.headers().allValues(CORRELATION)).containsExactly(correlation);
        assertThat(body(response).get("errorCode").asString()).isEqualTo(code);
        assertThat(body(response).get("correlationId").asString()).isEqualTo(correlation);
        assertThat(response.body()).doesNotContain("sensitive-test-marker");
    }

    private static String stubUrl() {
        return "http://127.0.0.1:" + STUB.getAddress().getPort();
    }

    private static HttpServer startStub() {
        try {
            var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.setExecutor(STUB_EXECUTOR);
            server.createContext("/token", exchange -> {
                var form = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
                if (form.contains("client_id=middleware-crm&client_secret=test-crm")) {
                    respond(exchange, 200, "{\"access_token\":\"crm-test-token\",\"expires_in\":300,\"token_type\":\"Bearer\"}");
                } else if (form.contains("client_id=middleware-inventory&client_secret=test-inventory")) {
                    respond(exchange, 200, "{\"access_token\":\"inventory-test-token\",\"expires_in\":300,\"token_type\":\"Bearer\"}");
                } else {
                    respond(exchange, 401, "{}");
                }
            });
            server.createContext("/api/v1/customers/", MiddlewareApplicationTests::crm);
            server.createContext("/api/v1/inventory/check", MiddlewareApplicationTests::inventory);
            server.start();
            return server;
        } catch (IOException ex) {
            throw new UncheckedIOException(ex);
        }
    }

    private static void crm(HttpExchange exchange) throws IOException {
        if (!"Bearer crm-test-token".equals(exchange.getRequestHeaders().getFirst("Authorization"))) {
            respond(exchange, 401, "{}");
            return;
        }
        DEPENDENCY_CALLS.add("crm:" + exchange.getRequestHeaders().getFirst(CORRELATION));
        String id = exchange.getRequestURI().getPath().substring("/api/v1/customers/".length());
        if ("missing".equals(id)) {
            respond(exchange, 404, "{}");
        } else if (BEHAVIOR.get() == Behavior.RETRY_AFTER_RECOVER
                && calls("crm", exchange.getRequestHeaders().getFirst(CORRELATION)) == 1) {
            exchange.getResponseHeaders().set("Retry-After", "1");
            respond(exchange, 429, "{}");
        } else if (BEHAVIOR.get() == Behavior.RETRY_AFTER) {
            exchange.getResponseHeaders().set("Retry-After", "60");
            respond(exchange, 429, "{}");
        } else if (BEHAVIOR.get() == Behavior.FORBIDDEN) {
            respond(exchange, 403, "{}");
        } else if (BEHAVIOR.get() == Behavior.UNAVAILABLE) {
            respond(exchange, 503, "{\"detail\":\"sensitive-test-marker\"}");
        } else {
            String status = "CUST-002".equals(id) ? "INACTIVE" : "ACTIVE";
            respond(exchange, 200, "{\"customerId\":\"" + id + "\",\"name\":\"Customer\",\"status\":\"" + status + "\"}");
        }
    }

    private static void inventory(HttpExchange exchange) throws IOException {
        if (!"Bearer inventory-test-token".equals(exchange.getRequestHeaders().getFirst("Authorization"))) {
            respond(exchange, 401, "{}");
            return;
        }
        DEPENDENCY_CALLS.add("inventory:" + exchange.getRequestHeaders().getFirst(CORRELATION));
        Behavior mode = BEHAVIOR.get();
        if (mode == Behavior.RECOVER_INVENTORY
                && calls("inventory", exchange.getRequestHeaders().getFirst(CORRELATION)) == 1) {
            respond(exchange, 503, "{}");
            return;
        }
        if (mode == Behavior.SLOW_INVENTORY) {
            try {
                Thread.sleep(1600);
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                exchange.close();
                return;
            }
        }
        if (mode == Behavior.MALFORMED) {
            respond(exchange, 200, "sensitive-test-marker");
            return;
        }
        var request = JSON.readTree(exchange.getRequestBody());
        var response = JSON.createObjectNode();
        var items = response.putArray("items");
        boolean allAvailable = true;
        for (var requested : request.get("items")) {
            String id = requested.get("productId").asString();
            boolean available = !"missing".equals(id);
            allAvailable &= available;
            var item = items.addObject().put("productId", id)
                    .put("requestedQuantity", requested.get("quantity").asInt())
                    .put("availableQuantity", available ? 100 : 0).put("available", available);
            if (available) {
                String price = mode == Behavior.MAX_PRICE ? "99999999999999999.99"
                        : "PROD-002".equals(id) ? "12.35" : "25.00";
                item.put("unitPrice", new java.math.BigDecimal(price)).put("currency", "USD");
            } else {
                item.putNull("unitPrice").putNull("currency");
            }
        }
        response.put("available", allAvailable);
        respond(exchange, 200, response.toString());
    }

    private static void respond(HttpExchange exchange, int status, String body) throws IOException {
        try (exchange) {
            byte[] output = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, output.length);
            exchange.getResponseBody().write(output);
        }
    }
}
