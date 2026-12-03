package io.github.komolafetemitope14.connectbridge.middleware;

import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Objects;

import io.github.komolafetemitope14.connectbridge.messaging.PermanentEventFailure;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class BillingResultHandler {

    public enum Outcome { APPLIED, ALREADY_PROCESSED }

    private final OrderRepository orders;

    BillingResultHandler(OrderRepository orders) {
        this.orders = orders;
    }

    @Transactional
    public Outcome apply(BillingResult result) {
        var status = result.validatedStatus();
        var now = OffsetDateTime.now(ZoneOffset.UTC);
        if (!orders.registerResult(result.eventId(), now)) {
            return Outcome.ALREADY_PROCESSED;
        }

        var order = orders.lock(result.transactionId())
                .orElseThrow(() -> new PermanentEventFailure("Billing result references an unknown order"));
        if (!order.correlationId().equals(result.correlationId())) {
            throw new PermanentEventFailure("Billing result does not match the order correlation identifier");
        }
        var payload = result.payload();
        if (order.status() != Order.Status.PENDING_BILLING) {
            if (order.status() == status && Objects.equals(order.invoiceId(), payload.invoiceId())
                    && Objects.equals(order.failureCode(), payload.failureCode())) {
                return Outcome.ALREADY_PROCESSED;
            }
            throw new PermanentEventFailure("Billing result conflicts with a terminal order state");
        }

        if (!orders.updateResult(order, status, payload.invoiceId(), payload.failureCode(), now)) {
            throw new IllegalStateException("Order changed while processing the billing result");
        }
        orders.audit(order.orderId(), "billing", "BILLING_RESULT", status.name(), order.correlationId(), now);
        return Outcome.APPLIED;
    }
}
