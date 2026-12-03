package io.github.komolafetemitope14.connectbridge.messaging;

import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import org.springframework.amqp.AmqpException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;

final class ConfirmedPublisher {
    enum Outcome { CONFIRMED, UNROUTABLE, NEGATIVE_CONFIRM, UNCERTAIN }

    private final RabbitTemplate rabbit;
    private final long timeoutMs;

    ConfirmedPublisher(RabbitTemplate rabbit, long timeoutMs) {
        if (timeoutMs < 100 || timeoutMs > 10000) {
            throw new IllegalArgumentException("Invalid confirmation timeout");
        }
        this.rabbit = rabbit;
        this.timeoutMs = timeoutMs;
    }

    Outcome send(String exchange, String key, Message message) {
        var confirmation = new CorrelationData();
        try {
            rabbit.send(exchange, key, message, confirmation);
            var result = confirmation.getFuture().get(timeoutMs, TimeUnit.MILLISECONDS);
            if (confirmation.getReturned() != null) {
                return Outcome.UNROUTABLE;
            }
            return result.isAck() ? Outcome.CONFIRMED : Outcome.NEGATIVE_CONFIRM;
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            return Outcome.UNCERTAIN;
        } catch (AmqpException | ExecutionException | TimeoutException ex) {
            return Outcome.UNCERTAIN;
        }
    }
}
