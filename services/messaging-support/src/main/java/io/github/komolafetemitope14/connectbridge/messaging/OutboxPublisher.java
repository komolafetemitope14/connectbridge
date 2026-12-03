package io.github.komolafetemitope14.connectbridge.messaging;

import java.time.OffsetDateTime;
import java.util.UUID;

import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.Scheduled;

final class OutboxPublisher {
    private static final org.slf4j.Logger LOG = LoggerFactory.getLogger(OutboxPublisher.class);
    private final JdbcClient jdbc;
    private final ConfirmedPublisher publisher;
    private final EventCodec codec;
    private final Topology.Flow flow;
    private final int burst;
    private final int cooldown;

    OutboxPublisher(JdbcClient jdbc, ConfirmedPublisher publisher, EventCodec codec, Topology.Flow flow,
                    int burst, int cooldown) {
        if (burst < 1 || burst > 10 || cooldown < 5 || cooldown > 3600) {
            throw new IllegalArgumentException("Invalid outbox retry policy");
        }
        this.jdbc = jdbc;
        this.publisher = publisher;
        this.codec = codec;
        this.flow = flow;
        this.burst = burst;
        this.cooldown = cooldown;
    }

    @Scheduled(fixedDelayString = "${connectbridge-messaging.poll-ms:250}")
    void poll() {
        var token = UUID.randomUUID();
        try {
            jdbc.sql("""
                    WITH candidate AS (
                        SELECT event_id FROM outbox_events
                        WHERE publication_status = 'PENDING' AND next_attempt_at <= clock_timestamp()
                          AND (lease_until IS NULL OR lease_until <= clock_timestamp())
                        ORDER BY next_attempt_at, event_id LIMIT 1 FOR UPDATE SKIP LOCKED
                    )
                    UPDATE outbox_events e SET lease_token = :token, lease_until = clock_timestamp() + interval '30 seconds',
                        attempt_count = e.attempt_count + 1
                    FROM candidate c WHERE e.event_id = c.event_id
                    RETURNING e.*
                    """).param("token", token).query((row, n) -> new Entry(row.getObject("event_id", UUID.class),
                            row.getString("event_type"), row.getInt("schema_version"), row.getString("correlation_id"),
                            row.getObject("created_at", OffsetDateTime.class), row.getString("payload"),
                            row.getInt("attempt_count")))
                    .optional().ifPresent(entry -> publish(entry, token));
        } catch (RuntimeException ex) {
            LOG.warn("Outbox poll or update failed; any leased record remains recoverable");
        }
    }

    private void publish(Entry entry, UUID token) {
        String error;
        try {
            var message = codec.encode(entry.id, entry.type, entry.version, entry.correlation, entry.created,
                    entry.payload, flow);
            var outcome = publisher.send(Topology.EVENTS, flow.queue, message);
            if (outcome == ConfirmedPublisher.Outcome.CONFIRMED) {
                jdbc.sql("""
                        UPDATE outbox_events SET publication_status = 'PUBLISHED', published_at = clock_timestamp(),
                            next_attempt_at = NULL, lease_token = NULL, lease_until = NULL, last_error_code = NULL
                        WHERE event_id = :id AND lease_token = :token
                        """).param("id", entry.id).param("token", token).update();
                return;
            }
            error = outcome.name();
        } catch (IllegalArgumentException | tools.jackson.core.JacksonException ex) {
            error = "INVALID_OUTBOX_EVENT";
        }
        int attempt = (entry.attempts - 1) % burst;
        int delay = attempt == burst - 1 || "INVALID_OUTBOX_EVENT".equals(error)
                ? cooldown : Math.min(1 << attempt, cooldown);
        jdbc.sql("""
                UPDATE outbox_events SET next_attempt_at = clock_timestamp() + make_interval(secs => :delay),
                    last_error_code = :error, lease_token = NULL, lease_until = NULL
                WHERE event_id = :id AND lease_token = :token
                """).param("delay", delay).param("error", error).param("id", entry.id).param("token", token).update();
        LOG.atWarn().addKeyValue("eventId", entry.id).addKeyValue("correlationId", entry.correlation)
                .addKeyValue("attempt", entry.attempts).addKeyValue("errorCode", error)
                .log("Outbox event remains pending");
    }

    private record Entry(UUID id, String type, int version, String correlation, OffsetDateTime created,
                         String payload, int attempts) {
    }
}
