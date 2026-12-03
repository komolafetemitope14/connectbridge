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

    public static void main(String[] args) {
        try {
            System.exit(run(args) ? 0 : 2);
        } catch (Exception ex) {
            // Broker exceptions can contain connection configuration.
            System.err.println("Operator command failed; inspect the private audit log and queue state");
            System.exit(1);
        }
    }

    private static boolean run(String[] args) throws Exception {
        boolean replay = args.length == 4 && "replay".equals(args[0]);
        if (!replay && !(args.length == 2 && "inspect".equals(args[0]))) {
            throw new IllegalArgumentException("Use inspect FLOW or replay FLOW EVENT_ID REASON");
        }
        var flow = switch (args[1]) {
            case "requests" -> Topology.Flow.REQUESTS;
            case "results" -> Topology.Flow.RESULTS;
            default -> throw new IllegalArgumentException("Unknown flow");
        };
        UUID expected = replay ? UUID.fromString(args[2]) : null;
        String reason = replay ? args[3].strip() : "";
        if (replay && (reason.isEmpty() || reason.length() > 240 || reason.chars().anyMatch(Character::isISOControl))) {
            throw new IllegalArgumentException("A concise replay reason is required");
        }

        String password = System.getenv("CB_RABBIT_OPERATOR_PASSWORD");
        if (password == null || password.isBlank()) {
            throw new IllegalArgumentException("Operator credentials are required");
        }
        var nativeFactory = new ConnectionFactory();
        nativeFactory.setHost(System.getenv().getOrDefault("CB_RABBIT_HOST", "127.0.0.1"));
        nativeFactory.setPort(Integer.parseInt(System.getenv().getOrDefault("CB_RABBIT_PORT", "5678")));
        nativeFactory.setVirtualHost("/connectbridge");
        nativeFactory.setUsername(OPERATOR);
        nativeFactory.setPassword(password);
        nativeFactory.setConnectionTimeout(2000);
        nativeFactory.setHandshakeTimeout(3000);
        nativeFactory.setAutomaticRecoveryEnabled(false);

        Path audit = Path.of("data/phase8-rabbit/replay-audit.ndjson");
        UUID action = UUID.randomUUID();
        if (replay) {
            append(audit, action, expected, flow, reason, "STARTED");
        }
        try (var connection = nativeFactory.newConnection(); var channel = connection.createChannel()) {
            GetResponse entry = channel.basicGet(flow.queue + ".dlq", false);
            if (entry == null) {
                if (replay) append(audit, action, expected, flow, reason, "EMPTY");
                System.out.println("Dead-letter queue is empty");
                return !replay;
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
                if (replay) append(audit, action, expected, flow, reason, "INVALID_HEAD");
                channel.basicNack(tag, false, true);
                System.out.println("Head delivery has an invalid envelope and was retained for investigation");
                return !replay;
            }
            if (!replay) {
                channel.basicNack(tag, false, true);
                System.out.println("Head event " + event.eventId() + " (" + event.eventType() + ")");
                return true;
            }
            if (!event.eventId().equals(expected)) {
                append(audit, action, expected, flow, reason, "HEAD_MISMATCH");
                channel.basicNack(tag, false, true);
                return false;
            }
            var outcome = publish(nativeFactory, flow, message);
            append(audit, action, expected, flow, reason, outcome.name());
            if (outcome != ConfirmedPublisher.Outcome.CONFIRMED) {
                channel.basicNack(tag, false, true);
                return false;
            }
            channel.basicAck(tag, false);
            append(audit, action, expected, flow, reason, "ACK_SENT");
            System.out.println("Confirmed replay of " + expected);
            return true;
        } catch (Exception ex) {
            if (replay) append(audit, action, expected, flow, reason, "INTERRUPTED_OR_UNCERTAIN");
            throw ex;
        }
    }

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

    private static void append(Path audit, UUID action, UUID id, Topology.Flow flow, String reason, String outcome)
            throws IOException {
        if (!Files.isDirectory(audit.getParent()) || Files.isSymbolicLink(audit)) {
            throw new IOException("Private audit directory is missing");
        }
        byte[] record = JSON.writeValueAsBytes(Map.of("actionId", action.toString(), "operator", OPERATOR,
                "eventId", id.toString(), "flow", flow.name(), "reason", reason, "outcome", outcome,
                "timestamp", Instant.now().toString()));
        try (var file = FileChannel.open(audit, StandardOpenOption.CREATE, StandardOpenOption.WRITE,
                StandardOpenOption.APPEND); var lock = file.lock()) {
            var line = ByteBuffer.allocate(record.length + 1);
            line.put(record).put((byte) '\n').flip();
            while (line.hasRemaining()) {
                file.write(line);
            }
            file.force(true);
        }
    }
}
