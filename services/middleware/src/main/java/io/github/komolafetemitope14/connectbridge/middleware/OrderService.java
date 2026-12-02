package io.github.komolafetemitope14.connectbridge.middleware;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.json.JsonMapper;

@Service
class OrderService {

    private static final String CLIENT_SCOPE = "local-development";
    private static final BigDecimal MAX_TOTAL = new BigDecimal("99999999999999999.99");

    private final OrderRepository orders;
    private final BusinessClients dependencies;
    private final TransactionTemplate transaction;
    private final JsonMapper json;

    OrderService(OrderRepository orders, BusinessClients dependencies, TransactionTemplate transaction, JsonMapper json) {
        this.orders = orders;
        this.dependencies = dependencies;
        this.transaction = transaction;
        this.json = json;
    }

    Order.Accepted accept(String key, OrderRequest request, String correlationId) {
        var ids = new HashSet<String>();
        for (var item : request.items()) {
            if (!ids.add(item.productId())) {
                throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
            }
        }

        String fingerprint = OrderFingerprint.of(request);
        var existing = orders.replay(CLIENT_SCOPE, key);
        if (existing.isPresent()) {
            return replay(existing.get(), fingerprint);
        }

        List<Order.Item> pricedItems = dependencies.validateAndPrice(request, correlationId);
        var total = pricedItems.stream().map(item -> item.unitPrice().multiply(BigDecimal.valueOf(item.quantity())))
                .reduce(new BigDecimal("0.00"), BigDecimal::add);
        if (total.compareTo(MAX_TOTAL) > 0) {
            throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
        }
        var now = OffsetDateTime.now(ZoneOffset.UTC);
        var order = new Order("ORD-" + UUID.randomUUID(), request.customerId(), Order.Status.PENDING_BILLING,
                total, "USD", null, correlationId, null, 0, now, now);
        try {
            return Objects.requireNonNull(transaction.execute(status -> persist(key, fingerprint, order, pricedItems)));
        } catch (ConcurrentAcceptance ex) {
            return replay(orders.replay(CLIENT_SCOPE, key).orElseThrow(), fingerprint);
        }
    }

    private Order.Accepted persist(String key, String fingerprint, Order order, List<Order.Item> items) {
        orders.insert(order, CLIENT_SCOPE, items);
        var accepted = new Order.Accepted(order.orderId(), order.status(), order.correlationId());
        if (!orders.storeReplay(CLIENT_SCOPE, key, fingerprint, order, json.writeValueAsString(accepted))) {
            throw new ConcurrentAcceptance();
        }
        orders.enqueueBilling(order, json.writeValueAsString(Map.of("orderId", order.orderId(),
                "customerId", order.customerId(), "totalAmount", order.totalAmount(), "currency", order.currency())));
        orders.audit(order.orderId(), CLIENT_SCOPE, "ORDER_ACCEPTED", "ACCEPTED",
                order.correlationId(), order.createdAt());
        return accepted;
    }

    private Order.Accepted replay(OrderRepository.Replay replay, String fingerprint) {
        if (!replay.fingerprint().equals(fingerprint)) {
            throw new ApiFailure(ApiFailure.Reason.IDEMPOTENCY_CONFLICT);
        }
        return json.readValue(replay.response(), Order.Accepted.class);
    }

    Order.Details get(String orderId) {
        var order = orders.find(orderId, CLIENT_SCOPE)
                .orElseThrow(() -> new ApiFailure(ApiFailure.Reason.RESOURCE_NOT_FOUND));
        return new Order.Details(order, orders.items(orderId));
    }

    private static final class ConcurrentAcceptance extends RuntimeException {
    }
}
