package io.github.komolafetemitope14.connectbridge.middleware;

import java.nio.file.Path;
import java.util.Set;
import java.util.UUID;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import io.github.komolafetemitope14.connectbridge.messaging.ReplayOperator;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class ReplayController {
    private final String host;
    private final int port;
    private final String password;
    private final Path audit;

    ReplayController(@Value("${spring.rabbitmq.host:127.0.0.1}") String host,
                     @Value("${spring.rabbitmq.port:5678}") int port,
                     @Value("${CONNECTBRIDGE_REPLAY_BROKER_PASSWORD:}") String password,
                     @Value("${CONNECTBRIDGE_REPLAY_AUDIT_PATH:data/phase8-rabbit/replay-audit.ndjson}") Path audit) {
        this.host = host;
        this.port = port;
        this.password = password;
        this.audit = audit;
    }

    @GetMapping("/api/v1/operations/dead-letters/{flow}")
    ReplayOperator.Outcome inspect(@PathVariable String flow, JwtAuthenticationToken principal) {
        return execute(flow, null, "", principal.getToken());
    }

    @PostMapping("/api/v1/operations/dead-letters/{flow}/replay")
    ReplayOperator.Outcome replay(@PathVariable String flow, @RequestBody ReplayRequest request,
                                  JwtAuthenticationToken principal) {
        if (request.eventId() == null || request.reason() == null || request.reason().isBlank()
                || request.reason().length() > 240 || request.reason().chars().anyMatch(Character::isISOControl)) {
            throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
        }
        return execute(flow, request.eventId(), request.reason().strip(), principal.getToken());
    }

    private ReplayOperator.Outcome execute(String flow, UUID eventId, String reason, Jwt principal) {
        if (!Set.of("requests", "results").contains(flow)) {
            throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
        }
        if (password.isBlank()) {
            throw new ApiFailure(ApiFailure.Reason.DEPENDENCY_CONFIGURATION_ERROR);
        }
        try {
            return ReplayOperator.execute(flow, eventId, reason,
                    principal.getIssuer() + "|" + principal.getSubject(), host, port, password, audit);
        } catch (Exception ex) {
            throw new ApiFailure(ApiFailure.Reason.DEPENDENCY_UNAVAILABLE);
        }
    }

    record ReplayRequest(UUID eventId, String reason) {}
}
