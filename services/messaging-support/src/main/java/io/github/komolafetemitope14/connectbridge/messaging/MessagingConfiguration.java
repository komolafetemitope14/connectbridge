package io.github.komolafetemitope14.connectbridge.messaging;

import java.util.Locale;

import org.springframework.amqp.core.AcknowledgeMode;
import org.springframework.amqp.rabbit.connection.ConnectionFactory;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.amqp.rabbit.listener.SimpleMessageListenerContainer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.EnableScheduling;
import tools.jackson.databind.json.JsonMapper;

@Configuration(proxyBeanMethods = false)
@EnableScheduling
@ConditionalOnProperty(name = "connectbridge-messaging.enabled", havingValue = "true")
public class MessagingConfiguration {
    @Bean
    EventCodec messagingCodec(JsonMapper json) {
        return new EventCodec(json);
    }

    @Bean
    ConfirmedPublisher confirmedPublisher(RabbitTemplate rabbit,
                                         @Value("${connectbridge-messaging.confirm-ms}") long timeout) {
        return new ConfirmedPublisher(rabbit, timeout);
    }

    @Bean
    Topology.Flow outgoing(@Value("${connectbridge-messaging.outgoing}") String flow) {
        return Topology.Flow.valueOf(flow.toUpperCase(Locale.ROOT));
    }

    @Bean
    OutboxPublisher outboxPublisher(JdbcClient jdbc, ConfirmedPublisher publisher, EventCodec codec, Topology.Flow flow,
                                    @Value("${connectbridge-messaging.publish-burst}") int burst,
                                    @Value("${connectbridge-messaging.cooldown-seconds}") int cooldown) {
        return new OutboxPublisher(jdbc, publisher, codec, flow, burst, cooldown);
    }

    @Bean
    <T> SimpleMessageListenerContainer billingEventListener(ConnectionFactory factory, EventHandler<T> handler,
                                                           EventCodec codec, ConfirmedPublisher publisher,
                                                           Topology.Flow flow,
                                                           @Value("${connectbridge-messaging.consumer-retries}") int retries) {
        var container = new SimpleMessageListenerContainer(factory);
        container.setQueueNames(flow.opposite().queue);
        container.setPrefetchCount(2);
        container.setConcurrentConsumers(2);
        container.setAcknowledgeMode(AcknowledgeMode.MANUAL);
        container.setMissingQueuesFatal(false);
        container.setRecoveryInterval(3000);
        container.setDefaultRequeueRejected(true);
        container.setMessageListener(new DeliveryListener<>(handler, codec, publisher, flow.opposite(), retries));
        return container;
    }
}
