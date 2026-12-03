package io.github.komolafetemitope14.connectbridge.middleware;

import io.github.komolafetemitope14.connectbridge.http.HttpSupportConfiguration;
import io.github.komolafetemitope14.connectbridge.messaging.MessagingConfiguration;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Import;

@SpringBootApplication
@Import({HttpSupportConfiguration.class, MessagingConfiguration.class})
public class MiddlewareApplication {

    public static void main(String[] args) {
        SpringApplication.run(MiddlewareApplication.class, args);
    }
}
