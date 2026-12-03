package io.github.komolafetemitope14.connectbridge.billing;

import org.junit.jupiter.api.BeforeEach;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import com.rabbitmq.client.AMQP;
import com.rabbitmq.client.ConnectionFactory;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doThrow;
import org.springframework.boot.test.context.SpringBootTest;

@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = "server.address=127.0.0.1"
)
class BillingApplicationTests {
    @MockitoBean
    JwtDecoder jwtDecoder;

    @BeforeEach
    void configureTestIdentity() {
        org.mockito.Mockito.when(jwtDecoder.decode(org.mockito.ArgumentMatchers.anyString()))
                .thenAnswer(call -> switch (call.<String>getArgument(0)) {
                    case "regression-user" -> identity("regression-user", "client-a", java.util.List.of("invoice:read"));
                    case "other-user" -> identity("other-user", "client-a", java.util.List.of("invoice:read"));
                    case "other-client" -> identity("regression-user", "client-b", java.util.List.of("invoice:read"));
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

    @Autowired BillingService billing;
    @Autowired JdbcClient jdbc;
    @MockitoSpyBean BillingRepository repository;
    @LocalServerPort int port;

    @Test
    void issuesInvoiceOnceAndExposesItThroughGet() throws Exception {
        var event = request("ORD-" + UUID.randomUUID(), "50.25");
        assertThat(billing.process(event)).isEqualTo(BillingService.Outcome.ISSUED);
        assertThat(billing.process(event)).isEqualTo(BillingService.Outcome.ALREADY_PROCESSED);
        assertThat(billing.process(request(event.transactionId(), "50.25")))
                .isEqualTo(BillingService.Outcome.ALREADY_PROCESSED);
        var invoice = repository.invoiceForOrder(event.transactionId()).orElseThrow();
        assertThat(completionCount(invoice.invoiceId())).isEqualTo(1);
        assertThat(jdbc.sql("SELECT correlation_id FROM outbox_events WHERE aggregate_id = :id")
                .param("id", invoice.invoiceId()).query(String.class).single()).isEqualTo(event.correlationId());
        var response = get(invoice.invoiceId());
        assertThat(response.statusCode()).isEqualTo(200);
        var result = JsonMapper.builder().build().readTree(response.body());
        assertThat(result.get("totalAmount").decimalValue()).isEqualByComparingTo("50.25");
        assertThat(result.get("status").asString()).isEqualTo("ISSUED");
        assertThat(result.get("createdAt").asString()).endsWith("Z");
        assertThat(get("unknown").statusCode()).isEqualTo(404);
    }

    @Test
    void simultaneousDeliveriesProduceOneInvoiceAndOneOutboxRecord() throws Exception {
        String orderId = "ORD-" + UUID.randomUUID();
        var first = request(orderId, "1.25");
        var second = request(orderId, "1.25");
        var start = new CountDownLatch(1);
        try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
            var a = executor.submit(() -> { start.await(); return billing.process(first); });
            var b = executor.submit(() -> { start.await(); return billing.process(second); });
            start.countDown();
            assertThat(java.util.List.of(a.get(10, TimeUnit.SECONDS), b.get(10, TimeUnit.SECONDS)))
                    .containsExactlyInAnyOrder(BillingService.Outcome.ISSUED, BillingService.Outcome.ALREADY_PROCESSED);
        }
        var invoice = repository.invoiceForOrder(orderId).orElseThrow();
        assertThat(completionCount(invoice.invoiceId())).isEqualTo(1);
    }

    @Test
    void outboxWriteFailureRollsBackInvoiceAndDeduplication() {
        var event = request("ORD-" + UUID.randomUUID(), "1.25");
        doThrow(new IllegalStateException("Injected outbox failure")).when(repository)
                .recordCompletion(any(), anyString(), anyString());
        assertThatThrownBy(() -> billing.process(event)).isInstanceOf(IllegalStateException.class);
        assertThat(repository.invoiceForOrder(event.transactionId())).isEmpty();
        assertThat(processedCount(event.eventId())).isZero();
    }

    @Test
    void rejectsSubCentAmountsAndConflictingOrderRedelivery() {
        var event = request("ORD-" + UUID.randomUUID(), "50.25");
        assertThat(billing.process(event)).isEqualTo(BillingService.Outcome.ISSUED);
        var conflict = request(event.transactionId(), "50.26");
        assertThatThrownBy(() -> billing.process(conflict)).isInstanceOf(IllegalStateException.class);
        assertThat(processedCount(conflict.eventId())).isZero();
        var invalid = request("ORD-" + UUID.randomUUID(), "10.001");
        assertThatThrownBy(() -> billing.process(invalid)).isInstanceOf(IllegalArgumentException.class);
        assertThat(processedCount(invalid.eventId())).isZero();
    }

    @Test
    void realBrokerRedeliveryAfterCommittedInvoiceDoesNotDuplicateEffects() throws Exception {
        var event = request("ORD-" + UUID.randomUUID(), "25.00");
        var json = JsonMapper.builder().build();
        var props = new AMQP.BasicProperties.Builder().contentType("application/json").deliveryMode(2)
                .messageId(event.eventId().toString()).correlationId(event.correlationId()).build();
        byte[] body = json.writeValueAsBytes(Map.of("eventId", event.eventId().toString(),
                "eventType", event.eventType(), "schemaVersion", event.schemaVersion(),
                "correlationId", event.correlationId(), "transactionId", event.transactionId(),
                "timestamp", event.timestamp().toString(), "payload", event.payload()));
        try (var connection = rabbit("middleware").newConnection(); var channel = connection.createChannel()) {
            channel.confirmSelect();
            channel.basicPublish("connectbridge.events", "billing.requests", true, props, body);
            channel.waitForConfirmsOrDie(3000);
        }
        try (var connection = rabbit("billing").newConnection(); var channel = connection.createChannel()) {
            var first = channel.basicGet("billing.requests", false);
            assertThat(first).isNotNull();
            assertThat(first.getProps().getMessageId()).isEqualTo(event.eventId().toString());
            assertThat(billing.process(json.readValue(first.getBody(), BillingRequest.class)))
                    .isEqualTo(BillingService.Outcome.ISSUED);
            assertThat(processedCount(event.eventId())).isEqualTo(1);
            // Disconnect after the PostgreSQL commit, leaving the real broker delivery unacknowledged.
        }
        try (var connection = rabbit("billing").newConnection(); var channel = connection.createChannel()) {
            var retry = channel.basicGet("billing.requests", false);
            assertThat(retry).isNotNull();
            assertThat(retry.getEnvelope().isRedeliver()).isTrue();
            assertThat(billing.process(json.readValue(retry.getBody(), BillingRequest.class)))
                    .isEqualTo(BillingService.Outcome.ALREADY_PROCESSED);
            channel.basicAck(retry.getEnvelope().getDeliveryTag(), false);
        }
        var invoice = repository.invoiceForOrder(event.transactionId()).orElseThrow();
        assertThat(completionCount(invoice.invoiceId())).isEqualTo(1);
        assertThat(processedCount(event.eventId())).isEqualTo(1);
    }

    private ConnectionFactory rabbit(String username) {
        var factory = new ConnectionFactory();
        factory.setHost(System.getenv().getOrDefault("CB_RABBIT_HOST", "127.0.0.1"));
        factory.setPort(Integer.parseInt(System.getenv().getOrDefault("CB_RABBIT_PORT", "5678")));
        factory.setVirtualHost("/connectbridge");
        factory.setUsername(username);
        factory.setPassword(java.util.Objects.requireNonNull(
                System.getenv("CB_RABBIT_" + username.toUpperCase(java.util.Locale.ROOT) + "_PASSWORD")));
        factory.setConnectionTimeout(2000);
        return factory;
    }

    private BillingRequest request(String orderId, String amount) {
        return new BillingRequest(UUID.randomUUID(), "BillingRequested", 1, "billing-test", orderId,
                Instant.now(), new BillingRequest.Payload(orderId, "CUST-001", new BigDecimal(amount), "USD"));
    }

    private int completionCount(String invoiceId) {
        return jdbc.sql("SELECT count(*) FROM outbox_events WHERE aggregate_id = :id")
                .param("id", invoiceId).query(Integer.class).single();
    }

    private int processedCount(UUID eventId) {
        return jdbc.sql("SELECT count(*) FROM processed_messages WHERE event_id = :id")
                .param("id", eventId).query(Integer.class).single();
    }

    private HttpResponse<String> get(String invoiceId) throws Exception {
        try (var client = HttpClient.newHttpClient()) {
            var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/v1/invoices/" + invoiceId))
                .header("Authorization", "Bearer regression-user")
                    .timeout(Duration.ofSeconds(5)).build();
            return client.send(request, HttpResponse.BodyHandlers.ofString());
        }
    }
}
