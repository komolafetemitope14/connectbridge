package io.github.komolafetemitope14.connectbridge.messaging;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;

import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

final class EventCodec {
    static final int MAX_BYTES = 64 * 1024;
    private static final Pattern ID = Pattern.compile("[A-Za-z0-9._-]{1,64}");
    private static final Pattern CORRELATION = Pattern.compile("[A-Za-z0-9._-]{1,128}");
    private static final BigDecimal MAX_AMOUNT = new BigDecimal("99999999999999999.99");
    private final JsonMapper json;

    EventCodec(JsonMapper json) {
        this.json = json.rebuild()
                .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS, DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS)
                .build();
    }

    record Envelope(UUID eventId, String eventType, int schemaVersion, String correlationId,
                    String transactionId, String timestamp, JsonNode payload) {
    }

    <T> T decode(Message message, Class<T> target, Topology.Flow flow) {
        inspect(message, flow);
        try {
            return json.readValue(message.getBody(), target);
        } catch (JacksonException ex) {
            throw new IllegalArgumentException("Invalid event payload");
        }
    }

    Envelope inspect(Message message, Topology.Flow flow) {
        if (message.getBody().length > MAX_BYTES || !"application/json".equals(message.getMessageProperties().getContentType())) {
            throw new IllegalArgumentException("Invalid event encoding");
        }
        try {
            Envelope event = json.readValue(message.getBody(), Envelope.class);
            if (event == null || event.eventId() == null || event.schemaVersion() != 1
                    || !matches(CORRELATION, event.correlationId()) || !matches(ID, event.transactionId())
                    || event.timestamp() == null || !event.timestamp().endsWith("Z")
                    || event.payload() == null || !event.payload().isObject() || !typeMatches(event.eventType(), flow)
                    || !event.transactionId().equals(event.payload().path("orderId").asString())
                    || !event.eventId().toString().equals(message.getMessageProperties().getMessageId())
                    || !event.correlationId().equals(message.getMessageProperties().getCorrelationId())) {
                throw new IllegalArgumentException("Invalid event envelope");
            }
            Instant.parse(event.timestamp());
            validatePayload(event);
            return event;
        } catch (JacksonException | java.time.DateTimeException ex) {
            throw new IllegalArgumentException("Invalid event encoding");
        }
    }

    Message encode(UUID id, String type, int version, String correlation, OffsetDateTime created, String payload,
                   Topology.Flow flow) {
        JsonNode data = json.readTree(payload);
        byte[] body = json.writeValueAsBytes(Map.of(
                "eventId", id.toString(), "eventType", type, "schemaVersion", version, "correlationId", correlation,
                "transactionId", data.path("orderId").asString(), "timestamp", created.toInstant().toString(),
                "payload", data));
        Message message = MessageBuilder.withBody(body).setContentType("application/json")
                .setMessageId(id.toString()).setCorrelationId(correlation)
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT).build();
        inspect(message, flow);
        return message;
    }

    private static void validatePayload(Envelope event) {
        JsonNode payload = event.payload();
        boolean valid = switch (event.eventType()) {
            case "BillingRequested" -> {
                JsonNode amount = payload.path("totalAmount");
                yield payload.size() == 4 && matches(ID, payload.path("customerId").asString())
                        && "USD".equals(payload.path("currency").asString()) && amount.isNumber()
                        && amount.decimalValue().signum() >= 0 && amount.decimalValue().scale() <= 2
                        && amount.decimalValue().compareTo(MAX_AMOUNT) <= 0;
            }
            case "BillingCompleted" -> resultFields(payload) && matches(ID, payload.path("invoiceId").asString())
                    && absent(payload, "failureCode");
            case "BillingFailed" -> resultFields(payload) && absent(payload, "invoiceId")
                    && "BILLING_REJECTED".equals(payload.path("failureCode").asString());
            default -> false;
        };
        if (!valid) {
            throw new IllegalArgumentException("Invalid event payload");
        }
    }

    private static boolean absent(JsonNode payload, String field) {
        return !payload.has(field) || payload.path(field).isNull();
    }

    private static boolean resultFields(JsonNode payload) {
        for (String field : payload.propertyNames()) {
            if (!Set.of("orderId", "invoiceId", "failureCode").contains(field)) {
                return false;
            }
        }
        return true;
    }

    static boolean matches(Pattern pattern, String value) {
        return value != null && pattern.matcher(value).matches();
    }

    private static boolean typeMatches(String type, Topology.Flow flow) {
        return flow == Topology.Flow.REQUESTS ? "BillingRequested".equals(type)
                : "BillingCompleted".equals(type) || "BillingFailed".equals(type);
    }
}
