package io.github.komolafetemitope14.connectbridge.middleware;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.regex.Pattern;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import io.github.komolafetemitope14.connectbridge.http.RequestCorrelation;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class OrderController {

    private static final Pattern KEY = Pattern.compile("[A-Za-z0-9._-]{1,128}");
    private final OrderService orders;

    OrderController(OrderService orders) {
        this.orders = orders;
    }

    @PostMapping(path = "/api/v1/orders", consumes = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<Order.Accepted> submit(@Valid @RequestBody OrderRequest request, HttpServletRequest http,
                                          JwtAuthenticationToken identity) {
        var values = http.getHeaders("Idempotency-Key");
        String key = values.hasMoreElements() ? values.nextElement() : "";
        if (values.hasMoreElements() || !KEY.matcher(key).matches()) {
            throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
        }

        var accepted = orders.accept(scope(identity.getToken()), key, request, RequestCorrelation.from(http));
        return ResponseEntity.accepted().location(URI.create("/api/v1/orders/" + accepted.orderId()))
                .body(accepted);
    }

    @GetMapping("/api/v1/orders/{orderId}")
    Order.Details get(@PathVariable @jakarta.validation.constraints.Pattern(regexp = "[A-Za-z0-9._-]{1,64}")
                      String orderId, JwtAuthenticationToken identity) {
        return orders.get(scope(identity.getToken()), orderId);
    }

    static String scope(Jwt identity) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            for (String claim : new String[]{identity.getIssuer().toString(), identity.getSubject(),
                    identity.getClaimAsString("azp")}) {
                digest.update((claim.length() + ":").getBytes(StandardCharsets.US_ASCII));
                digest.update(claim.getBytes(StandardCharsets.UTF_8));
            }
            return "oidc:" + HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }
}
