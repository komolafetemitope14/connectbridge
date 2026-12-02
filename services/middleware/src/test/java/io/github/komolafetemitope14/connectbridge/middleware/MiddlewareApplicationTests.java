package io.github.komolafetemitope14.connectbridge.middleware;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetSocketAddress;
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
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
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
    properties = "server.address=127.0.0.1"
)
class MiddlewareApplicationTests {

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

    enum Behavior { NORMAL, SLOW_INVENTORY, UNAVAILABLE, MALFORMED, MAX_PRICE }

    @Autowired JdbcClient jdbc;
    @Autowired BillingResultHandler results;
    @MockitoSpyBean OrderRepository repository;
    @LocalServerPort int port;
    private final HttpClient client = HttpClient.newHttpClient();

    @DynamicPropertySource
    static void configureStubs(DynamicPropertyRegistry properties) {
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
        assertThat(repository.replay("local-development", key)).isEmpty();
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

    private HttpRequest.Builder base(String path) {
        return HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(8));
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
            server.createContext("/api/v1/customers/", MiddlewareApplicationTests::crm);
            server.createContext("/api/v1/inventory/check", MiddlewareApplicationTests::inventory);
            server.start();
            return server;
        } catch (IOException ex) {
            throw new UncheckedIOException(ex);
        }
    }

    private static void crm(HttpExchange exchange) throws IOException {
        DEPENDENCY_CALLS.add("crm:" + exchange.getRequestHeaders().getFirst(CORRELATION));
        String id = exchange.getRequestURI().getPath().substring("/api/v1/customers/".length());
        if ("missing".equals(id)) {
            respond(exchange, 404, "{}");
        } else if (BEHAVIOR.get() == Behavior.UNAVAILABLE) {
            respond(exchange, 503, "{\"detail\":\"sensitive-test-marker\"}");
        } else {
            String status = "CUST-002".equals(id) ? "INACTIVE" : "ACTIVE";
            respond(exchange, 200, "{\"customerId\":\"" + id + "\",\"name\":\"Customer\",\"status\":\"" + status + "\"}");
        }
    }

    private static void inventory(HttpExchange exchange) throws IOException {
        DEPENDENCY_CALLS.add("inventory:" + exchange.getRequestHeaders().getFirst(CORRELATION));
        Behavior mode = BEHAVIOR.get();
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
