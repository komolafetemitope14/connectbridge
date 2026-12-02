package io.github.komolafetemitope14.connectbridge.middleware;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;

record Order(String orderId, String customerId, Status status, BigDecimal totalAmount, String currency,
             String invoiceId, String correlationId, String failureCode, long version,
             OffsetDateTime createdAt, OffsetDateTime updatedAt) {

    enum Status { PENDING_BILLING, COMPLETED, FAILED }

    record Item(String productId, int quantity, BigDecimal unitPrice) {
    }

    record Accepted(String orderId, Status status, String correlationId) {
    }

    record Details(String orderId, String customerId, Status status, List<Item> items, BigDecimal totalAmount,
                   String currency, String invoiceId, String correlationId, String createdAt, String updatedAt) {

        Details(Order order, List<Item> items) {
            this(order.orderId, order.customerId, order.status, items, order.totalAmount, order.currency,
                    order.invoiceId, order.correlationId, order.createdAt.toInstant().toString(),
                    order.updatedAt.toInstant().toString());
        }
    }
}
