package io.github.komolafetemitope14.connectbridge.billing;

import java.math.RoundingMode;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Map;
import java.util.UUID;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import io.github.komolafetemitope14.connectbridge.messaging.PermanentEventFailure;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

@Service
public class BillingService {

    public enum Outcome { ISSUED, REJECTED, ALREADY_PROCESSED }

    private final BillingRepository repository;
    private final JsonMapper json;
    private final String rejectedCustomer;

    BillingService(BillingRepository repository, JsonMapper json,
                   @Value("${CB_BILLING_REJECT_CUSTOMER:}") String rejectedCustomer) {
        this.repository = repository;
        this.json = json;
        this.rejectedCustomer = rejectedCustomer;
    }

    Invoice get(String invoiceId) {
        return repository.invoice(invoiceId)
                .orElseThrow(() -> new ApiFailure(ApiFailure.Reason.RESOURCE_NOT_FOUND));
    }

    @Transactional
    public Outcome process(BillingRequest request) {
        request.validate();
        var now = OffsetDateTime.now(ZoneOffset.UTC);
        if (!repository.register(request.eventId(), now)) {
            return Outcome.ALREADY_PROCESSED;
        }

        var payload = request.payload();
        repository.lockOrder(payload.orderId());
        var previousRejection = repository.rejectionCorrelation(payload.orderId());
        if (previousRejection.isPresent()) {
            if (!previousRejection.get().equals(request.correlationId())) {
                throw new PermanentEventFailure("Billing request conflicts with the existing rejection");
            }
            return Outcome.ALREADY_PROCESSED;
        }
        if (payload.customerId().equals(rejectedCustomer)
                && repository.invoiceForOrder(payload.orderId()).isEmpty()) {
            repository.recordRejection(payload.orderId(), request.correlationId(), now, json.writeValueAsString(
                    Map.of("orderId", payload.orderId(), "failureCode", "BILLING_REJECTED")));
            return Outcome.REJECTED;
        }

        var invoice = new Invoice("INV-" + UUID.randomUUID(), payload.orderId(), payload.customerId(),
                payload.totalAmount().setScale(2, RoundingMode.UNNECESSARY), payload.currency(),
                "ISSUED", now.toInstant());
        if (!repository.insertInvoice(invoice)) {
            Invoice previous = repository.invoiceForOrder(payload.orderId()).orElseThrow();
            if (!previous.customerId().equals(invoice.customerId())
                    || previous.totalAmount().compareTo(invoice.totalAmount()) != 0
                    || !previous.currency().equals(invoice.currency())) {
                throw new PermanentEventFailure("Billing request conflicts with the existing invoice");
            }
            return Outcome.ALREADY_PROCESSED;
        }

        repository.recordCompletion(invoice, request.correlationId(), json.writeValueAsString(
                Map.of("orderId", invoice.orderId(), "invoiceId", invoice.invoiceId())));
        return Outcome.ISSUED;
    }
}
