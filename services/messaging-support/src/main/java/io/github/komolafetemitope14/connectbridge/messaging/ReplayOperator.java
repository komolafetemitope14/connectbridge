package io.github.komolafetemitope14.connectbridge.messaging;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;

import com.rabbitmq.client.ConnectionFactory;
import com.rabbitmq.client.GetResponse;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.rabbit.connection.CachingConnectionFactory;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import tools.jackson.core.StreamReadFeature;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.MapperFeature;
import tools.jackson.databind.json.JsonMapper;

public final class ReplayOperator {
    private static final String OPERATOR = "operator";
    private static final JsonMapper JSON = JsonMapper.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES)
            .disable(MapperFeature.ALLOW_COERCION_OF_SCALARS)
            .build();

    private ReplayOperator() {
    }

    public static Outcome execute(String flowName, UUID expected, String reason, String actor,
                                  String host, int port, String password, Path audit) throws Exception {
        boolean replay = expected != null;
        var flow = switch (flowName) {
            case "requests" -> Topology.Flow.REQUESTS;
            case "results" -> Topology.Flow.RESULTS;
            default -> throw new IllegalArgumentException("Unknown flow");
        };
        if (replay && (reason.isEmpty() || reason.length() > 240 || reason.chars().anyMatch(Character::isISOControl))) {
            throw new IllegalArgumentException("A concise replay reason is required");
        }

        if (password == null || password.isBlank()) {
            throw new IllegalArgumentException("Operator credentials are required");
        }
        var nativeFactory = new ConnectionFactory();
        nativeFactory.setHost(host);
        nativeFactory.setPort(port);
        nativeFactory.setVirtualHost("/connectbridge");
        nativeFactory.setUsername(OPERATOR);
        nativeFactory.setPassword(password);
        nativeFactory.setConnectionTimeout(2000);
        nativeFactory.setHandshakeTimeout(3000);
        nativeFactory.setAutomaticRecoveryEnabled(false);

        UUID action = UUID.randomUUID();
        String operation = replay ? "REPLAY" : "INSPECT";
        append(audit, action, expected, flow, reason, "STARTED", actor, operation);
        try (var connection = nativeFactory.newConnection(); var channel = connection.createChannel()) {
            GetResponse entry = channel.basicGet(flow.queue + ".dlq", false);
            if (entry == null) {
                append(audit, action, expected, flow, reason, "EMPTY", actor, operation);
                return new Outcome("EMPTY", null, null);
            }
            long tag = entry.getEnvelope().getDeliveryTag();
            var codec = new EventCodec(JSON);
            Message message = MessageBuilder.withBody(entry.getBody())
                    .setContentType(entry.getProps().getContentType())
                    .setMessageId(entry.getProps().getMessageId())
                    .setCorrelationId(entry.getProps().getCorrelationId())
                    .setDeliveryMode(MessageDeliveryMode.PERSISTENT).build();
            EventCodec.Envelope event;
            try {
                event = codec.inspect(message, flow);
            } catch (IllegalArgumentException ex) {
                append(audit, action, expected, flow, reason, "INVALID_HEAD", actor, operation);
                channel.basicNack(tag, false, true);
                return new Outcome("INVALID_HEAD", null, null);
            }
            if (!replay) {
                channel.basicNack(tag, false, true);
                append(audit, action, event.eventId(), flow, reason, "RETAINED", actor, operation);
                return new Outcome("RETAINED", event.eventId(), event.eventType());
            }
            if (!event.eventId().equals(expected)) {
                append(audit, action, expected, flow, reason, "HEAD_MISMATCH", actor, operation);
                channel.basicNack(tag, false, true);
                return new Outcome("HEAD_MISMATCH", null, null);
            }
            var outcome = publish(nativeFactory, flow, message);
            append(audit, action, expected, flow, reason, outcome.name(), actor, operation);
            if (outcome != ConfirmedPublisher.Outcome.CONFIRMED) {
                channel.basicNack(tag, false, true);
                return new Outcome(outcome.name(), expected, event.eventType());
            }
            channel.basicAck(tag, false);
            append(audit, action, expected, flow, reason, "ACK_SENT", actor, operation);
            return new Outcome("ACK_SENT", expected, event.eventType());
        } catch (Exception ex) {
            append(audit, action, expected, flow, reason, "INTERRUPTED_OR_UNCERTAIN", actor, operation);
            throw ex;
        }
    }

    public record Outcome(String status, UUID eventId, String eventType) {}

    private static ConfirmedPublisher.Outcome publish(ConnectionFactory nativeFactory, Topology.Flow flow,
                                                       Message message) {
        var factory = new CachingConnectionFactory(nativeFactory);
        factory.setPublisherConfirmType(CachingConnectionFactory.ConfirmType.CORRELATED);
        factory.setPublisherReturns(true);
        var template = new RabbitTemplate(factory);
        template.setMandatory(true);
        try {
            return new ConfirmedPublisher(template, 3000).send(Topology.EVENTS, flow.queue, message);
        } finally {
            template.stop();
            factory.destroy();
        }
    }

    private static synchronized void append(Path audit, UUID action, UUID id, Topology.Flow flow,
                                            String reason, String outcome, String actor, String operation)
            throws IOException {
        if (!Files.isDirectory(audit.getParent()) || Files.isSymbolicLink(audit)) {
            throw new IOException("Private audit directory is missing");
        }
        byte[] record = JSON.writeValueAsBytes(Map.of("actionId", action.toString(), "operator", actor, "action", operation,
                "eventId", id == null ? "" : id.toString(), "flow", flow.name(), "reason", reason, "outcome", outcome,
                "timestamp", Instant.now().toString()));
        try (var file = FileChannel.open(audit, StandardOpenOption.CREATE, StandardOpenOption.WRITE,
                StandardOpenOption.APPEND, java.nio.file.LinkOption.NOFOLLOW_LINKS); var lock = file.lock()) {
            var line = ByteBuffer.allocate(record.length + 1);
            line.put(record).put((byte) '\n').flip();
            while (line.hasRemaining()) {
                file.write(line);
            }
            file.force(true);
        }
    }
}
