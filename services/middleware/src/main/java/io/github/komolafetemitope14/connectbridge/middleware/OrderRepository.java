package io.github.komolafetemitope14.connectbridge.middleware;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class OrderRepository {

    record Replay(String fingerprint, String response) {
    }

    private final JdbcClient jdbc;

    OrderRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    Optional<Order> find(String id, String scope) {
        return jdbc.sql("SELECT * FROM orders WHERE order_id = :id AND client_scope = :scope")
                .param("id", id).param("scope", scope).query(OrderRepository::order).optional();
    }

    Optional<Order> lock(String id) {
        return jdbc.sql("SELECT * FROM orders WHERE order_id = :id FOR UPDATE")
                .param("id", id).query(OrderRepository::order).optional();
    }

    List<Order.Item> items(String orderId) {
        return jdbc.sql("""
                SELECT product_id, quantity, unit_price FROM order_items WHERE order_id = :id ORDER BY product_id
                """).param("id", orderId).query((row, index) -> new Order.Item(
                row.getString("product_id"), row.getInt("quantity"), row.getBigDecimal("unit_price"))).list();
    }

    Optional<Replay> replay(String scope, String key) {
        return jdbc.sql("""
                SELECT request_fingerprint, acceptance_response::text
                FROM idempotency_records WHERE client_scope = :scope AND idempotency_key = :key
                """).param("scope", scope).param("key", key)
                .query((row, index) -> new Replay(row.getString(1), row.getString(2))).optional();
    }

    void insert(Order order, String scope, List<Order.Item> items) {
        jdbc.sql("""
                INSERT INTO orders (order_id, client_scope, customer_id, status, total_amount, currency,
                    correlation_id, version, created_at, updated_at)
                VALUES (:id, :scope, :customer, :status, :amount, :currency, :correlation, 0, :now, :now)
                """).param("id", order.orderId()).param("scope", scope).param("customer", order.customerId())
                .param("status", order.status().name()).param("amount", order.totalAmount())
                .param("currency", order.currency()).param("correlation", order.correlationId())
                .param("now", order.createdAt()).update();
        for (var item : items) {
            jdbc.sql("""
                    INSERT INTO order_items (order_item_id, order_id, product_id, quantity, unit_price)
                    VALUES (:item, :order, :product, :quantity, :price)
                    """).param("item", UUID.randomUUID()).param("order", order.orderId())
                    .param("product", item.productId()).param("quantity", item.quantity())
                    .param("price", item.unitPrice()).update();
        }
    }

    boolean storeReplay(String scope, String key, String fingerprint, Order order, String response) {
        return jdbc.sql("""
                INSERT INTO idempotency_records (client_scope, idempotency_key, request_fingerprint, order_id,
                    acceptance_response, created_at)
                VALUES (:scope, :key, :fingerprint, :id, CAST(:response AS jsonb), :now)
                ON CONFLICT (client_scope, idempotency_key) DO NOTHING
                """).param("scope", scope).param("key", key).param("fingerprint", fingerprint)
                .param("id", order.orderId()).param("response", response).param("now", order.createdAt()).update() == 1;
    }

    void enqueueBilling(Order order, String payload) {
        jdbc.sql("""
                INSERT INTO outbox_events (event_id, aggregate_type, aggregate_id, event_type, schema_version,
                    correlation_id, payload, publication_status, attempt_count, next_attempt_at, created_at)
                VALUES (:eventId, 'ORDER', :orderId, 'BillingRequested', 1, :correlation,
                    CAST(:payload AS jsonb), 'PENDING', 0, :now, :now)
                """).param("eventId", UUID.randomUUID()).param("orderId", order.orderId())
                .param("correlation", order.correlationId()).param("payload", payload)
                .param("now", order.createdAt()).update();
    }

    void audit(String id, String actor, String action, String outcome, String correlationId, OffsetDateTime now) {
        jdbc.sql("""
                INSERT INTO audit_events (audit_id, order_id, actor, action, outcome, correlation_id, created_at)
                VALUES (:audit, :id, :actor, :action, :outcome, :correlation, :now)
                """).param("audit", UUID.randomUUID()).param("id", id).param("actor", actor)
                .param("action", action).param("outcome", outcome).param("correlation", correlationId)
                .param("now", now).update();
    }

    boolean registerResult(UUID eventId, OffsetDateTime now) {
        return jdbc.sql("""
                INSERT INTO processed_messages (consumer_name, event_id, processed_at)
                VALUES ('billing-result', :id, :now)
                ON CONFLICT (consumer_name, event_id) DO NOTHING
                """).param("id", eventId).param("now", now).update() == 1;
    }

    boolean updateResult(Order current, Order.Status status, String invoiceId, String failureCode, OffsetDateTime now) {
        return jdbc.sql("""
                UPDATE orders SET status = :status, invoice_id = :invoice, failure_code = :failure,
                    version = version + 1, updated_at = :now
                WHERE order_id = :id AND status = 'PENDING_BILLING' AND version = :version
                """).param("status", status.name()).param("invoice", invoiceId).param("failure", failureCode)
                .param("now", now).param("id", current.orderId()).param("version", current.version()).update() == 1;
    }

    private static Order order(ResultSet row, int index) throws SQLException {
        return new Order(row.getString("order_id"), row.getString("customer_id"),
                Order.Status.valueOf(row.getString("status")), row.getBigDecimal("total_amount"),
                row.getString("currency"), row.getString("invoice_id"), row.getString("correlation_id"),
                row.getString("failure_code"), row.getLong("version"),
                row.getObject("created_at", OffsetDateTime.class), row.getObject("updated_at", OffsetDateTime.class));
    }
}
