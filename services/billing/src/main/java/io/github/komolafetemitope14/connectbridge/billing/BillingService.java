package io.github.komolafetemitope14.connectbridge.billing;

import java.math.RoundingMode;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Map;
import java.util.UUID;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

@Service
public class BillingService {

    public enum Outcome { ISSUED, ALREADY_PROCESSED }

    private final BillingRepository repository;
    private final JsonMapper json;

    BillingService(BillingRepository repository, JsonMapper json) {
        this.repository = repository;
        this.json = json;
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
        var invoice = new Invoice("INV-" + UUID.randomUUID(), payload.orderId(), payload.customerId(),
                payload.totalAmount().setScale(2, RoundingMode.UNNECESSARY), payload.currency(),
                "ISSUED", now.toInstant());
        if (!repository.insertInvoice(invoice)) {
            Invoice previous = repository.invoiceForOrder(payload.orderId()).orElseThrow();
            if (!previous.customerId().equals(invoice.customerId())
                    || previous.totalAmount().compareTo(invoice.totalAmount()) != 0
                    || !previous.currency().equals(invoice.currency())) {
                throw new IllegalStateException("Billing request conflicts with the existing invoice");
            }
            return Outcome.ALREADY_PROCESSED;
        }

        repository.recordCompletion(invoice, request.correlationId(), json.writeValueAsString(
                Map.of("orderId", invoice.orderId(), "invoiceId", invoice.invoiceId())));
        return Outcome.ISSUED;
    }
}
