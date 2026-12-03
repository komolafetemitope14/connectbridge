package io.github.komolafetemitope14.connectbridge.middleware;

import io.github.komolafetemitope14.connectbridge.messaging.EventHandler;
import org.springframework.stereotype.Component;

@Component
class BillingEventConsumer implements EventHandler<BillingResult> {
    private final BillingResultHandler billing;

    BillingEventConsumer(BillingResultHandler billing) {
        this.billing = billing;
    }

    @Override
    public Class<BillingResult> eventClass() {
        return BillingResult.class;
    }

    @Override
    public void process(BillingResult event) {
        billing.apply(event);
    }
}
