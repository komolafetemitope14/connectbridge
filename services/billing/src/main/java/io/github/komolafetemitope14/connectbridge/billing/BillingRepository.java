package io.github.komolafetemitope14.connectbridge.billing;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class BillingRepository {

    private static final String CONSUMER = "billing-request";

    private final JdbcClient jdbc;

    BillingRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    Optional<Invoice> invoice(String id) {
        return jdbc.sql("SELECT * FROM invoices WHERE invoice_id = :id")
                .param("id", id).query(BillingRepository::invoice).optional();
    }

    Optional<Invoice> invoiceForOrder(String orderId) {
        return jdbc.sql("SELECT * FROM invoices WHERE order_id = :id")
                .param("id", orderId).query(BillingRepository::invoice).optional();
    }

    boolean register(UUID eventId, OffsetDateTime now) {
        return jdbc.sql("""
                INSERT INTO processed_messages (consumer_name, event_id, processed_at)
                VALUES (:consumer, :id, :now) ON CONFLICT (consumer_name, event_id) DO NOTHING
                """).param("consumer", CONSUMER).param("id", eventId).param("now", now).update() == 1;
    }

    boolean insertInvoice(Invoice invoice) {
        return jdbc.sql("""
                INSERT INTO invoices (invoice_id, order_id, customer_id, total_amount, currency, status, created_at)
                VALUES (:invoiceId, :orderId, :customerId, :totalAmount, :currency, :status, :createdAt)
                ON CONFLICT (order_id) DO NOTHING
                """).param("invoiceId", invoice.invoiceId()).param("orderId", invoice.orderId())
                .param("customerId", invoice.customerId()).param("totalAmount", invoice.totalAmount())
                .param("currency", invoice.currency()).param("status", invoice.status())
                .param("createdAt", invoice.createdAt().atOffset(ZoneOffset.UTC)).update() == 1;
    }

    void recordCompletion(Invoice invoice, String correlationId, String payload) {
        jdbc.sql("""
                INSERT INTO outbox_events (event_id, aggregate_type, aggregate_id, event_type, schema_version,
                    correlation_id, payload, publication_status, attempt_count, next_attempt_at, created_at)
                VALUES (:id, 'INVOICE', :invoice, 'BillingCompleted', 1, :correlation,
                    CAST(:payload AS jsonb), 'PENDING', 0, :now, :now)
                """).param("id", UUID.randomUUID()).param("invoice", invoice.invoiceId())
                .param("correlation", correlationId).param("payload", payload)
                .param("now", invoice.createdAt().atOffset(ZoneOffset.UTC)).update();
    }

    void lockOrder(String orderId) {
        jdbc.sql("SELECT pg_advisory_xact_lock(hashtextextended(:id, 0))")
                .param("id", orderId).query((row, index) -> Boolean.TRUE).single();
    }

    Optional<String> rejectionCorrelation(String orderId) {
        return jdbc.sql("""
                SELECT correlation_id FROM outbox_events WHERE event_type = 'BillingFailed' AND aggregate_id = :id
                """).param("id", orderId).query(String.class).optional();
    }

    void recordRejection(String orderId, String correlation, OffsetDateTime now, String payload) {
        jdbc.sql("""
                INSERT INTO outbox_events (event_id, aggregate_type, aggregate_id, event_type, schema_version,
                    correlation_id, payload, publication_status, attempt_count, next_attempt_at, created_at)
                VALUES (:id, 'ORDER', :order, 'BillingFailed', 1, :correlation,
                    CAST(:payload AS jsonb), 'PENDING', 0, :now, :now)
                """).param("id", UUID.randomUUID()).param("order", orderId).param("correlation", correlation)
                .param("payload", payload).param("now", now).update();
    }

    private static Invoice invoice(ResultSet row, int index) throws SQLException {
        return new Invoice(row.getString("invoice_id"), row.getString("order_id"),
                row.getString("customer_id"), row.getBigDecimal("total_amount"),
                row.getString("currency"), row.getString("status"),
                row.getObject("created_at", OffsetDateTime.class).toInstant());
    }
}
