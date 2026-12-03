package io.github.komolafetemitope14.connectbridge.messaging;

import java.io.IOException;
import java.time.OffsetDateTime;
import java.util.UUID;

import com.rabbitmq.client.Channel;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;
import org.slf4j.MDC;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.ReturnedMessage;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;

class MessagingTests {
    private final EventCodec codec = new EventCodec(JsonMapper.builder().build());

    @ParameterizedTest
    @EnumSource(ConfirmedPublisher.Outcome.class)
    void distinguishesConfirmOutcomes(ConfirmedPublisher.Outcome outcome) {
        var rabbit = mock(RabbitTemplate.class);
        var message = event();
        doAnswer(call -> {
            var confirmation = call.<CorrelationData>getArgument(3);
            if (outcome == ConfirmedPublisher.Outcome.UNROUTABLE) {
                confirmation.setReturned(new ReturnedMessage(message, 312, "NO_ROUTE", Topology.EVENTS, "test"));
            }
            if (outcome != ConfirmedPublisher.Outcome.UNCERTAIN) {
                confirmation.getFuture().complete(new CorrelationData.Confirm(
                        outcome != ConfirmedPublisher.Outcome.NEGATIVE_CONFIRM, null));
            }
            return null;
        }).when(rabbit).send(anyString(), anyString(), any(Message.class), any(CorrelationData.class));
        assertThat(new ConfirmedPublisher(rabbit, 100).send(Topology.EVENTS, "test", message)).isEqualTo(outcome);
    }

    @Test
    void preservesMonetaryPrecisionAndEventIdentity() {
        var message = event();
        var event = codec.inspect(message, Topology.Flow.REQUESTS);
        assertThat(event.eventId().toString()).isEqualTo(message.getMessageProperties().getMessageId());
        assertThat(event.payload().path("totalAmount").decimalValue()).isEqualByComparingTo("99999999999999999.99");
        message.getMessageProperties().setCorrelationId("different");
        assertThatThrownBy(() -> codec.inspect(message, Topology.Flow.REQUESTS)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void acknowledgesOnlyAfterHandlerAndRestoresCorrelationWhenAckFails() throws Exception {
        Channel channel = mock(Channel.class);
        var message = event();
        message.getMessageProperties().setDeliveryTag(42L);
        var committed = new java.util.concurrent.atomic.AtomicBoolean();
        doAnswer(call -> {
            assertThat(committed).isTrue();
            throw new IOException("connection interrupted after commit");
        }).when(channel).basicAck(42L, false);
        var listener = listener(event -> {
            assertThat(MDC.get("correlationId")).isEqualTo("test-correlation");
            committed.set(true);
        }, mock(ConfirmedPublisher.class));
        MDC.put("correlationId", "calling-context");
        try {
            assertThatThrownBy(() -> listener.onMessage(message, channel)).isInstanceOf(IOException.class);
            assertThat(MDC.get("correlationId")).isEqualTo("calling-context");
        } finally {
            MDC.remove("correlationId");
        }
    }

    @Test
    void failedTransferRequeuesWithoutAcknowledgingOriginal() throws Exception {
        Channel channel = mock(Channel.class);
        var message = event();
        message.getMessageProperties().setDeliveryTag(42L);
        var rabbit = mock(RabbitTemplate.class);
        var listener = listener(event -> { throw new org.springframework.dao.TransientDataAccessResourceException("transient"); },
                new ConfirmedPublisher(rabbit, 100));
        listener.onMessage(message, channel);
        verify(channel, never()).basicAck(42L, false);
        verify(channel).basicReject(42L, true);
    }

    @Test
    void exhaustedRetryConfirmsDeadLetterBeforeAcknowledging() throws Exception {
        Channel channel = mock(Channel.class);
        var message = event();
        message.getMessageProperties().setDeliveryTag(42L);
        message.getMessageProperties().setHeader("cb-attempt", 3);
        var rabbit = mock(RabbitTemplate.class);
        doAnswer(call -> {
            assertThat(call.<String>getArgument(0)).isEqualTo(Topology.DEAD);
            assertThat(call.<String>getArgument(1)).isEqualTo("billing.requests.dlq");
            Message outgoing = call.getArgument(2);
            assertThat(outgoing.getMessageProperties().getMessageId()).isEqualTo(message.getMessageProperties().getMessageId());
            verify(channel, never()).basicAck(42L, false);
            call.<CorrelationData>getArgument(3).getFuture().complete(new CorrelationData.Confirm(true, null));
            return null;
        }).when(rabbit).send(anyString(), anyString(), any(Message.class), any(CorrelationData.class));
        listener(event -> { throw new org.springframework.dao.TransientDataAccessResourceException("transient"); }, new ConfirmedPublisher(rabbit, 100))
                .onMessage(message, channel);
        verify(channel).basicAck(42L, false);
    }

    private DeliveryListener<EventCodec.Envelope> listener(java.util.function.Consumer<EventCodec.Envelope> process,
                                                           ConfirmedPublisher publisher) {
        var handler = new EventHandler<EventCodec.Envelope>() {
            public Class<EventCodec.Envelope> eventClass() { return EventCodec.Envelope.class; }
            public void process(EventCodec.Envelope event) { process.accept(event); }
        };
        return new DeliveryListener<>(handler, codec, publisher, Topology.Flow.REQUESTS, 3);
    }

    private Message event() {
        return codec.encode(UUID.randomUUID(), "BillingRequested", 1, "test-correlation", OffsetDateTime.now(),
                """
                {"orderId":"ORD-1","customerId":"CUST-001","totalAmount":99999999999999999.99,"currency":"USD"}
                """, Topology.Flow.REQUESTS);
    }
}
