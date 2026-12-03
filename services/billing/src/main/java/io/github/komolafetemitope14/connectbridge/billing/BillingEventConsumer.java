package io.github.komolafetemitope14.connectbridge.billing;

import io.github.komolafetemitope14.connectbridge.messaging.EventHandler;
import org.springframework.stereotype.Component;

@Component
class BillingEventConsumer implements EventHandler<BillingRequest> {
    private final BillingService billing;

    BillingEventConsumer(BillingService billing) {
        this.billing = billing;
    }

    @Override
    public Class<BillingRequest> eventClass() {
        return BillingRequest.class;
    }

    @Override
    public void process(BillingRequest event) {
        billing.process(event);
    }
}
