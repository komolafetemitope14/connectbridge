package io.github.komolafetemitope14.connectbridge.middleware;

import java.time.Instant;
import java.util.UUID;
import java.util.regex.Pattern;

public record BillingResult(UUID eventId, String eventType, int schemaVersion, String correlationId,
                            String transactionId, Instant timestamp, Payload payload) {

    private static final Pattern ID = Pattern.compile("[A-Za-z0-9._-]{1,64}");
    private static final Pattern CORRELATION = Pattern.compile("[A-Za-z0-9._-]{1,128}");

    public record Payload(String orderId, String invoiceId, String failureCode) {
    }

    Order.Status validatedStatus() {
        if (eventId == null || schemaVersion != 1 || timestamp == null || correlationId == null
                || !CORRELATION.matcher(correlationId).matches() || payload == null || !validId(transactionId)
                || !transactionId.equals(payload.orderId())) {
            throw invalid();
        }
        if ("BillingCompleted".equals(eventType) && validId(payload.invoiceId()) && payload.failureCode() == null) {
            return Order.Status.COMPLETED;
        }
        if ("BillingFailed".equals(eventType) && payload.invoiceId() == null
                && "BILLING_REJECTED".equals(payload.failureCode())) {
            return Order.Status.FAILED;
        }
        throw invalid();
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid billing result event");
    }

    private static boolean validId(String value) {
        return value != null && ID.matcher(value).matches();
    }
}
