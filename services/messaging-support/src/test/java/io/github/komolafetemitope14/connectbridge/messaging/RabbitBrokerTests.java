package io.github.komolafetemitope14.connectbridge.messaging;

import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import com.rabbitmq.client.AMQP;
import org.springframework.amqp.core.MessageBuilder;
import java.util.UUID;

import com.rabbitmq.client.ConnectionFactory;
import org.junit.jupiter.api.Test;
import org.springframework.amqp.rabbit.connection.CachingConnectionFactory;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;

class RabbitBrokerTests {
    @Test
    void confirmsPersistentPublicationAndRetainsUnacknowledgedDelivery() throws Exception {
        var factory = new CachingConnectionFactory(connection("middleware"));
        factory.setPublisherConfirmType(CachingConnectionFactory.ConfirmType.CORRELATED);
        factory.setPublisherReturns(true);
        var template = new RabbitTemplate(factory);
        template.setMandatory(true);
        var id = UUID.randomUUID();
        var message = new EventCodec(JsonMapper.builder().build()).encode(id, "BillingRequested", 1, "broker-test",
                OffsetDateTime.now(), """
                        {"orderId":"ORD-broker-test","customerId":"CUST-001","totalAmount":12.35,"currency":"USD"}
                        """, Topology.Flow.REQUESTS);
        try {
            assertThat(new ConfirmedPublisher(template, 3000).send(Topology.EVENTS, "billing.requests", message))
                    .isEqualTo(ConfirmedPublisher.Outcome.CONFIRMED);
            try (var connection = connection("billing").newConnection(); var channel = connection.createChannel()) {
                var received = channel.basicGet("billing.requests", false);
                assertThat(received).isNotNull();
                assertThat(received.getProps().getDeliveryMode()).isEqualTo(2);
                assertThat(received.getProps().getMessageId()).isEqualTo(id.toString());
                // Deliberately close the live connection with the delivery outstanding.
            }
            try (var connection = connection("billing").newConnection(); var channel = connection.createChannel()) {
                var received = channel.basicGet("billing.requests", false);
                assertThat(received).isNotNull();
                assertThat(received.getEnvelope().isRedeliver()).isTrue();
                assertThat(received.getProps().getMessageId()).isEqualTo(id.toString());
                channel.basicAck(received.getEnvelope().getDeliveryTag(), false);
            }
        } finally {
            template.stop();
            factory.destroy();
        }
    }

    @Test
    void malformedRealDeliveryIsConfirmedIntoQuarantineWithoutRetry() throws Exception {
        String id = UUID.randomUUID().toString();
        byte[] malformed = "{invalid-json".getBytes(StandardCharsets.UTF_8);
        var properties = new AMQP.BasicProperties.Builder().messageId(id).contentType("application/json")
                .correlationId("malformed-broker-test").deliveryMode(2).build();
        try (var connection = connection("middleware").newConnection(); var channel = connection.createChannel()) {
            channel.confirmSelect();
            channel.basicPublish(Topology.EVENTS, "billing.requests", true, properties, malformed);
            channel.waitForConfirmsOrDie(3000);
        }

        var factory = new CachingConnectionFactory(connection("billing"));
        factory.setPublisherConfirmType(CachingConnectionFactory.ConfirmType.CORRELATED);
        factory.setPublisherReturns(true);
        var template = new RabbitTemplate(factory);
        template.setMandatory(true);
        try (var connection = connection("billing").newConnection(); var channel = connection.createChannel()) {
            var received = channel.basicGet("billing.requests", false);
            assertThat(received).isNotNull();
            assertThat(received.getProps().getMessageId()).isEqualTo(id);
            var raw = MessageBuilder.withBody(received.getBody())
                    .setMessageId(received.getProps().getMessageId())
                    .setContentType(received.getProps().getContentType())
                    .setCorrelationId(received.getProps().getCorrelationId()).build();
            raw.getMessageProperties().setDeliveryTag(received.getEnvelope().getDeliveryTag());
            var handler = new EventHandler<EventCodec.Envelope>() {
                public Class<EventCodec.Envelope> eventClass() { return EventCodec.Envelope.class; }
                public void process(EventCodec.Envelope event) {
                    throw new AssertionError("Malformed event reached the business handler");
                }
            };
            new DeliveryListener<>(handler, new EventCodec(JsonMapper.builder().build()),
                    new ConfirmedPublisher(template, 3000), Topology.Flow.REQUESTS, 3).onMessage(raw, channel);
        } finally {
            template.stop();
            factory.destroy();
        }
        try (var connection = connection("operator").newConnection(); var channel = connection.createChannel()) {
            var quarantined = channel.basicGet("billing.requests.dlq", false);
            assertThat(quarantined).isNotNull();
            assertThat(quarantined.getProps().getMessageId()).isEqualTo(id);
            assertThat(quarantined.getProps().getHeaders().get("cb-attempt")).isEqualTo(0);
            assertThat(String.valueOf(quarantined.getProps().getHeaders().get("cb-failure"))).isEqualTo("INVALID_EVENT");
            assertThat(quarantined.getBody()).isEqualTo(malformed);
            // Acknowledge only this disposable test fixture after verifying its retained body.
            channel.basicAck(quarantined.getEnvelope().getDeliveryTag(), false);
        }
    }

    private ConnectionFactory connection(String user) {
        var factory = new ConnectionFactory();
        factory.setHost(System.getenv().getOrDefault("CB_RABBIT_HOST", "127.0.0.1"));
        factory.setPort(Integer.parseInt(System.getenv().getOrDefault("CB_RABBIT_PORT", "5678")));
        factory.setVirtualHost("/connectbridge");
        factory.setUsername(user);
        factory.setPassword(java.util.Objects.requireNonNull(
                System.getenv("CB_RABBIT_" + user.toUpperCase(java.util.Locale.ROOT) + "_PASSWORD")));
        factory.setConnectionTimeout(2000);
        return factory;
    }
}
