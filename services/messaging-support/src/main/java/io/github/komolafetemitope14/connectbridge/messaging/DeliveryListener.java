package io.github.komolafetemitope14.connectbridge.messaging;

import java.io.IOException;
import java.util.UUID;
import java.util.regex.Pattern;

import com.rabbitmq.client.Channel;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.rabbit.listener.api.ChannelAwareMessageListener;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.RecoverableDataAccessException;
import org.springframework.dao.TransientDataAccessException;
import org.springframework.transaction.CannotCreateTransactionException;
import org.springframework.transaction.TransactionSystemException;

final class DeliveryListener<T> implements ChannelAwareMessageListener {
    private static final Logger LOG = LoggerFactory.getLogger(DeliveryListener.class);
    private static final Pattern CORRELATION = Pattern.compile("[A-Za-z0-9._-]{1,128}");
    private static final String ATTEMPT = "cb-attempt";
    private static final String FAILURE = "cb-failure";
    private final EventHandler<T> handler;
    private final EventCodec codec;
    private final ConfirmedPublisher publisher;
    private final Topology.Flow flow;
    private final int retries;

    DeliveryListener(EventHandler<T> handler, EventCodec codec, ConfirmedPublisher publisher, Topology.Flow flow,
                     int retries) {
        if (retries < 0 || retries > 3) {
            throw new IllegalArgumentException("Invalid consumer retry limit");
        }
        this.handler = handler;
        this.codec = codec;
        this.publisher = publisher;
        this.flow = flow;
        this.retries = retries;
    }

    @Override
    public void onMessage(Message message, Channel channel) throws Exception {
        String previous = MDC.get("correlationId");
        var properties = message.getMessageProperties();
        String correlation = properties.getCorrelationId();
        if (EventCodec.matches(CORRELATION, correlation)) {
            MDC.put("correlationId", correlation);
        } else {
            MDC.remove("correlationId");
        }
        try {
            process(message, channel, properties.getDeliveryTag());
        } finally {
            if (previous == null) {
                MDC.remove("correlationId");
            } else {
                MDC.put("correlationId", previous);
            }
        }
    }

    private void process(Message message, Channel channel, long tag) throws IOException {
        try {
            handler.process(codec.decode(message, handler.eventClass(), flow));
        } catch (IllegalArgumentException ex) {
            transfer(message, channel, tag, "INVALID_EVENT", true);
            return;
        } catch (PermanentEventFailure ex) {
            transfer(message, channel, tag, "BUSINESS_CONFLICT", true);
            return;
        } catch (TransientDataAccessException | RecoverableDataAccessException | DataAccessResourceFailureException
                 | CannotCreateTransactionException | TransactionSystemException ex) {
            transfer(message, channel, tag, "PROCESSING_FAILURE", false);
            return;
        } catch (RuntimeException ex) {
            transfer(message, channel, tag, "UNEXPECTED_PROCESSING_ERROR", true);
            return;
        }
        channel.basicAck(tag, false);
    }

    private void transfer(Message original, Channel channel, long tag, String code, boolean permanent)
            throws IOException {
        var properties = original.getMessageProperties();
        Object rawAttempt = properties.getHeader(ATTEMPT);
        int attempt = rawAttempt instanceof Integer count && count >= 0 && count <= 3 ? count : 0;
        boolean dead = permanent || attempt >= retries;
        String quarantine = properties.getMessageId();
        if (quarantine == null || quarantine.length() > 128) {
            quarantine = UUID.randomUUID().toString();
        }
        var transfer = MessageBuilder.withBody(original.getBody())
                .setContentType(properties.getContentType())
                .setCorrelationId(EventCodec.matches(CORRELATION, properties.getCorrelationId())
                        ? properties.getCorrelationId() : null)
                .setMessageId(quarantine)
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                .setHeader(ATTEMPT, dead ? attempt : attempt + 1)
                .setHeader(FAILURE, code).build();

        String routing = dead ? flow.queue + ".dlq" : flow.queue + ".retry." + (attempt + 1);
        var outcome = publisher.send(dead ? Topology.DEAD : Topology.RETRY, routing, transfer);
        LOG.atWarn().addKeyValue("errorCode", code).addKeyValue("attempt", attempt)
                .addKeyValue("outcome", outcome.name()).log(dead ? "Dead letter transfer" : "Retry transfer");
        if (outcome == ConfirmedPublisher.Outcome.CONFIRMED) {
            channel.basicAck(tag, false);
        } else {
            try {
                Thread.sleep(500);
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
            }
            // Quorum delivery-limit and at-least-once DLX protect repeated transfer failures.
            channel.basicReject(tag, true);
        }
    }
}
