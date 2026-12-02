package io.github.komolafetemitope14.connectbridge.billing;

import java.math.BigDecimal;

import jakarta.validation.constraints.Pattern;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
class InvoiceController {

    private final BillingService billing;

    InvoiceController(BillingService billing) {
        this.billing = billing;
    }

    @GetMapping("/api/v1/invoices/{invoiceId}")
    InvoiceResponse invoice(@PathVariable @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String invoiceId) {
        var invoice = billing.get(invoiceId);
        return new InvoiceResponse(invoice.invoiceId(), invoice.orderId(), invoice.customerId(),
                invoice.totalAmount(), invoice.currency(), invoice.status(), invoice.createdAt().toString());
    }

    record InvoiceResponse(String invoiceId, String orderId, String customerId, BigDecimal totalAmount,
                           String currency, String status, String createdAt) {
    }
}
