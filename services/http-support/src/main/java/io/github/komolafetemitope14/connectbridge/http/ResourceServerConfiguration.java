package io.github.komolafetemitope14.connectbridge.http;

import java.net.http.HttpClient;
import java.time.Duration;
import java.util.List;
import java.util.Map;

import jakarta.servlet.DispatcherType;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.JwtIssuerValidator;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.client.RestTemplate;
import tools.jackson.databind.json.JsonMapper;

@Configuration(proxyBeanMethods = false)
class ResourceServerConfiguration {
    private static final org.slf4j.Logger AUDIT = LoggerFactory.getLogger(ResourceServerConfiguration.class);

    private record Permission(HttpMethod method, String path, String authority) {}

    private static final Map<String, List<Permission>> PERMISSIONS = Map.of(
            "cb-orders-api", List.of(
                    new Permission(HttpMethod.POST, "/api/v1/orders", "orders-submit"),
                    new Permission(HttpMethod.GET, "/api/v1/orders/{orderId}", "orders-read-own"),
                    new Permission(HttpMethod.GET, "/api/v1/operations/dead-letters/{flow}", "operations-inspect"),
                    new Permission(HttpMethod.POST, "/api/v1/operations/dead-letters/{flow}/replay", "messaging-replay")),
            "cb-crm-api", List.of(
                    new Permission(HttpMethod.GET, "/api/v1/customers/{customerId}", "customers-read")),
            "cb-inventory-api", List.of(
                    new Permission(HttpMethod.GET, "/api/v1/products/{productId}", "inventory-check"),
                    new Permission(HttpMethod.POST, "/api/v1/inventory/check", "inventory-check")),
            "cb-billing-api", List.of(
                    new Permission(HttpMethod.GET, "/api/v1/invoices/{invoiceId}", "invoice:read")));

    @Bean
    JwtDecoder connectBridgeJwtDecoder(
            @Value("${connectbridge.security.issuer}") String issuer,
            @Value("${connectbridge.security.jwks}") String jwks,
            @Value("${connectbridge.security.audience}") String audience) {
        var client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
        var factory = new JdkClientHttpRequestFactory(client);
        factory.setReadTimeout(Duration.ofSeconds(2));
        var decoder = NimbusJwtDecoder.withJwkSetUri(jwks).jwsAlgorithm(SignatureAlgorithm.RS256)
                .restOperations(new RestTemplate(factory)).build();
        var standard = new DelegatingOAuth2TokenValidator<>(
                new JwtIssuerValidator(issuer), new JwtTimestampValidator(Duration.ZERO));
        decoder.setJwtValidator(jwt -> {
            var result = standard.validate(jwt);
            if (result.hasErrors()) {
                return result;
            }
            if (!List.of(audience).equals(jwt.getAudience()) || jwt.getExpiresAt() == null
                    || !hasText(jwt.getSubject()) || !(jwt.getClaims().get("azp") instanceof String clientId)
                    || !hasText(clientId) || !"Bearer".equals(jwt.getClaims().get("typ"))) {
                return OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token"));
            }
            return OAuth2TokenValidatorResult.success();
        });
        return token -> {
            try {
                return decoder.decode(token);
            } catch (JwtException ex) {
                // Key retrieval errors and invalid tokens both fail closed with a generic challenge.
                throw new BadJwtException("Token could not be verified");
            }
        };
    }

    private static boolean hasText(String value) {
        return value != null && !value.isBlank();
    }

    @Bean
    SecurityFilterChain connectBridgeFilterChain(HttpSecurity http, JsonMapper json,
            @Value("${connectbridge.security.audience}") String audience,
            @Value("${management.server.port:-1}") int managementPort,
            @Value("${server.port:8080}") int applicationPort) throws Exception {
        var converter = new JwtAuthenticationConverter();
        converter.setJwtGrantedAuthoritiesConverter(jwt -> {
            if (!(jwt.getClaims().get("permissions") instanceof List<?> permissions)) {
                return List.of();
            }
            return permissions.stream().filter(String.class::isInstance).map(String.class::cast)
                    .filter(ResourceServerConfiguration::hasText)
                    .map(SimpleGrantedAuthority::new)
                    .map(org.springframework.security.core.GrantedAuthority.class::cast).toList();
        });
        org.springframework.security.web.AuthenticationEntryPoint unauthenticated = (request, response, error) -> {
            AUDIT.atInfo().addKeyValue("action", "AUTHENTICATION").addKeyValue("outcome", "REJECTED")
                    .log("Security decision");
            response.setHeader("WWW-Authenticate", request.getHeader("Authorization") == null
                    ? "Bearer" : "Bearer error=\"invalid_token\"");
            response.setStatus(401);
            response.setContentType("application/problem+json");
            json.writeValue(response.getOutputStream(), ApiProblem.forStatus(401, request));
        };
        http.csrf(AbstractHttpConfigurer::disable)
                .requestCache(AbstractHttpConfigurer::disable)
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(auth -> {
                    auth.dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()
                            .requestMatchers(HttpMethod.GET, "/actuator/health/liveness",
                                    "/actuator/health/readiness").permitAll();
                    if (managementPort > 0 && managementPort != applicationPort) {
                        auth.requestMatchers(request -> HttpMethod.GET.matches(request.getMethod())
                                && request.getLocalPort() == managementPort
                                && request.getRequestURI().equals(request.getContextPath() + "/actuator/prometheus"))
                                .permitAll();
                    }
                    PERMISSIONS.getOrDefault(audience, List.of()).forEach(permission ->
                            auth.requestMatchers(permission.method(), permission.path())
                                    .hasAuthority(permission.authority()));
                    auth.anyRequest().denyAll();
                })
                .exceptionHandling(errors -> errors
                        .authenticationEntryPoint(unauthenticated)
                        .accessDeniedHandler((request, response, error) -> {
                            if (SecurityContextHolder.getContext().getAuthentication() instanceof JwtAuthenticationToken jwt) {
                                AUDIT.atInfo().addKeyValue("issuer", jwt.getToken().getIssuer())
                                        .addKeyValue("subject", jwt.getToken().getSubject())
                                        .addKeyValue("client", jwt.getToken().getClaimAsString("azp"))
                                        .addKeyValue("action", "AUTHORIZATION").addKeyValue("outcome", "DENIED")
                                        .log("Security decision");
                            }
                            response.setHeader("WWW-Authenticate", "Bearer error=\"insufficient_scope\"");
                            response.setStatus(403);
                            response.setContentType("application/problem+json");
                            json.writeValue(response.getOutputStream(), ApiProblem.forStatus(403, request));
                        }))
                .oauth2ResourceServer(server -> server.authenticationEntryPoint(unauthenticated)
                        .jwt(jwt -> jwt.jwtAuthenticationConverter(converter)));
        return http.build();
    }
}
