package io.github.komolafetemitope14.connectbridge.billing;

import java.math.BigDecimal;
import java.time.Instant;

record Invoice(String invoiceId, String orderId, String customerId, BigDecimal totalAmount, String currency,
               String status, Instant createdAt) {
}
