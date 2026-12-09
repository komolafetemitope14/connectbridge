package io.github.komolafetemitope14.connectbridge.middleware;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import jakarta.validation.Validator;
import org.apache.camel.Exchange;
import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
class OrderRoutes extends RouteBuilder {
    static final String XML_TO_JSON = "direct:priced-order-xml-to-json?block=false&synchronous=true";
    static final String JSON_TO_XML = "direct:priced-order-json-to-xml?block=false&synchronous=true";

    private static final String CRM = "direct:order-customer?block=false&synchronous=true";
    private static final String INVENTORY = "direct:order-inventory?block=false&synchronous=true";
    private static final String ORIGINAL = "connectbridge.orderRequest";

    private record CheckedInventory(boolean available, CanonicalOrder order) {}

    private final BusinessClients clients;
    private final DependencyRetry retry;
    private final CanonicalOrderCodec codec;
    private final Validator validator;

    OrderRoutes(BusinessClients clients, DependencyRetry retry, CanonicalOrderCodec codec, Validator validator) {
        this.clients = clients;
        this.retry = retry;
        this.codec = codec;
        this.validator = validator;
    }

    @Override
    public void configure() {
        errorHandler(defaultErrorHandler().maximumRedeliveries(0)
                .logExhausted(false).logStackTrace(false));

        from(OrderIntegration.ORDER).routeId("order-enrichment")
                .process(this::validateRequest)
                .to(CRM)
                .choice()
                    .when(exchange -> "INACTIVE".equals(exchange.getMessage().getBody(BusinessClients.CustomerView.class)
                            .status()))
                        .throwException(new ApiFailure(ApiFailure.Reason.CUSTOMER_INACTIVE))
                    .otherwise()
                        .to(INVENTORY)
                .end()
                .process(exchange -> exchange.getMessage().setBody(codec.json(
                        exchange.getMessage().getBody(CanonicalOrder.class))))
                .to(JSON_TO_XML)
                .to(XML_TO_JSON)
                .process(exchange -> {
                    var result = codec.readJson(exchange.getMessage().getBody(byte[].class));
                    DependencyRetry.ensureTime(deadline(exchange));
                    exchange.getMessage().setBody(result);
                });

        from(CRM).routeId("crm-eligibility")
                .process(exchange -> exchange.getMessage().setBody(retry.invoke(DependencyRetry.Dependency.CRM, deadline(exchange),
                        () -> clients.customer(original(exchange), correlation(exchange), deadline(exchange)))));

        from(INVENTORY).routeId("inventory-availability")
                .process(exchange -> exchange.getMessage().setBody(retry.invoke(DependencyRetry.Dependency.INVENTORY, deadline(exchange),
                        () -> clients.inventory(original(exchange), correlation(exchange), deadline(exchange)))))
                .process(this::validateInventory)
                .choice()
                    .when(exchange -> !exchange.getMessage().getBody(CheckedInventory.class).available())
                        .throwException(new ApiFailure(ApiFailure.Reason.INSUFFICIENT_INVENTORY))
                    .otherwise()
                        .process(exchange -> exchange.getMessage().setBody(
                                exchange.getMessage().getBody(CheckedInventory.class).order()))
                .end();

        from(JSON_TO_XML).routeId("priced-order-json-to-xml")
                .process(exchange -> exchange.getMessage().setBody(codec.xml(
                        codec.readJson(exchange.getMessage().getBody(byte[].class)))));

        from(XML_TO_JSON).routeId("priced-order-xml-to-json")
                .process(exchange -> exchange.getMessage().setBody(codec.json(
                        codec.readXml(exchange.getMessage().getBody(byte[].class)))));
    }

    private void validateRequest(Exchange exchange) {
        if (!(exchange.getMessage().getBody() instanceof OrderRequest request)
                || !validator.validate(request).isEmpty()) {
            throw CanonicalOrder.invalid();
        }
        OrderRequest.validateUniqueProducts(request);
        exchange.setProperty(ORIGINAL, request);
    }

    private void validateInventory(Exchange exchange) {
        var request = original(exchange);
        var inventory = exchange.getMessage().getBody(BusinessClients.InventoryView.class);
        var prices = clients.prices(request, inventory);
        exchange.getMessage().setBody(new CheckedInventory(inventory.available(),
                new CanonicalOrder(request.customerId(), "USD", prices)));
    }

    private static OrderRequest original(Exchange exchange) {
        return exchange.getProperty(ORIGINAL, OrderRequest.class);
    }

    private static long deadline(Exchange exchange) {
        return exchange.getProperty(OrderIntegration.DEADLINE, Long.class);
    }

    private static String correlation(Exchange exchange) {
        return exchange.getProperty(OrderIntegration.CORRELATION, String.class);
    }
}
