package io.github.komolafetemitope14.connectbridge.middleware;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.apache.camel.ExchangePattern;
import org.apache.camel.ProducerTemplate;
import org.slf4j.MDC;
import org.springframework.stereotype.Component;

@Component
class OrderIntegration {
    static final String ORDER = "direct:order-enrichment?block=false&synchronous=true";
    static final String CORRELATION = "connectbridge.correlationId";
    static final String DEADLINE = "connectbridge.deadline";
    private final ProducerTemplate routes;
    private final BusinessClients clients;

    OrderIntegration(ProducerTemplate routes, BusinessClients clients) {
        this.routes = routes;
        this.clients = clients;
    }

    CanonicalOrder price(OrderRequest order, String correlation) {
        String previous = MDC.get("correlationId");
        MDC.put("correlationId", correlation);
        try {
            var result = routes.send(ORDER, ExchangePattern.InOut, exchange -> {
                exchange.getMessage().setBody(order);
                exchange.setProperty(CORRELATION, correlation);
                exchange.setProperty(DEADLINE, clients.deadline());
            });
            if (result.getException() instanceof ApiFailure failure) {
                throw failure;
            }
            if (result.isFailed()) {
                throw new IllegalStateException("Order integration failed");
            }
            return result.getMessage().getBody(CanonicalOrder.class);
        } finally {
            if (previous == null) {
                MDC.remove("correlationId");
            } else {
                MDC.put("correlationId", previous);
            }
        }
    }
}
