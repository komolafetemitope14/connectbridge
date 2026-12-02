package io.github.komolafetemitope14.connectbridge.billing;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;
import java.util.regex.Pattern;

public record BillingRequest(UUID eventId, String eventType, int schemaVersion, String correlationId,
                             String transactionId, Instant timestamp, Payload payload) {

    private static final Pattern IDENTIFIER = Pattern.compile("[A-Za-z0-9._-]{1,64}");
    private static final Pattern CORRELATION = Pattern.compile("[A-Za-z0-9._-]{1,128}");

    public record Payload(String orderId, String customerId, BigDecimal totalAmount, String currency) {
    }

    void validate() {
        if (eventId == null || !"BillingRequested".equals(eventType) || schemaVersion != 1
                || correlationId == null || !CORRELATION.matcher(correlationId).matches()
                || timestamp == null || payload == null || !validId(payload.orderId)
                || !payload.orderId.equals(transactionId) || !validId(payload.customerId)
                || !validAmount(payload.totalAmount) || !"USD".equals(payload.currency)) {
            throw new IllegalArgumentException("Invalid billing request event");
        }
    }

    private static boolean validId(String value) {
        return value != null && IDENTIFIER.matcher(value).matches();
    }

    private static boolean validAmount(BigDecimal amount) {
        return amount != null && amount.signum() >= 0 && amount.scale() <= 2
                && amount.compareTo(new BigDecimal("99999999999999999.99")) <= 0;
    }
}
