package io.github.komolafetemitope14.connectbridge.http;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.JwtException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class ResourceServerConfigurationTests {
    private static final String ISSUER = "http://issuer.test/realms/connectbridge";
    private static final String AUDIENCE = "cb-orders-api";

    @Test
    void verifiesSignatureAndClaimsAndFailsClosedWithoutKeys() throws Exception {
        var key = new RSAKeyGenerator(2048).keyID("verified").generate();
        var unknown = new RSAKeyGenerator(2048).keyID("unknown").generate();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var jwks = new JWKSet(key.toPublicJWK()).toString().getBytes(StandardCharsets.UTF_8);
        server.createContext("/certs", exchange -> {
            try (exchange) {
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, jwks.length);
                exchange.getResponseBody().write(jwks);
            }
        });
        server.start();
        try {
            var decoder = new ResourceServerConfiguration().connectBridgeJwtDecoder(ISSUER,
                    "http://127.0.0.1:" + server.getAddress().getPort() + "/certs", AUDIENCE);
            var signer = new RSASSASigner(key);
            Instant now = Instant.now();
            var valid = claims(now);
            var header = new JWSHeader.Builder(JWSAlgorithm.RS256)
                    .type(JOSEObjectType.JWT).keyID("verified").build();
            var validToken = signed(header, valid, signer);
            assertThat(decoder.decode(validToken).getSubject()).isEqualTo("subject");
            for (var invalid : new JWTClaimsSet.Builder[]{
                    claims(now).issuer("http://other.test"),
                    claims(now).audience("cb-billing-api"),
                    claims(now).audience(java.util.List.of(AUDIENCE, "cb-billing-api")),
                    claims(now).expirationTime(Date.from(now.minusSeconds(1))),
                    claims(now).expirationTime(null),
                    claims(now).notBeforeTime(Date.from(now.plusSeconds(60))),
                    claims(now).subject(null),
                    claims(now).claim("azp", null),
                    claims(now).claim("azp", 7),
                    claims(now).claim("typ", "ID")
            }) {
                assertThatThrownBy(() -> decoder.decode(signed(header, invalid, signer))).isInstanceOf(JwtException.class);
            }
            assertThatThrownBy(() -> decoder.decode(signed(header, valid, new RSASSASigner(unknown))))
                    .isInstanceOf(JwtException.class);
            var otherAlgorithm = new JWSHeader.Builder(JWSAlgorithm.RS512).keyID("verified").build();
            assertThatThrownBy(() -> decoder.decode(signed(otherAlgorithm, valid, signer)))
                    .isInstanceOf(JwtException.class);
            server.stop(0);
            assertThat(decoder.decode(validToken).getSubject()).isEqualTo("subject");
            var unknownHeader = new JWSHeader.Builder(JWSAlgorithm.RS256).keyID("unknown").build();
            assertThatThrownBy(() -> decoder.decode(signed(unknownHeader, valid, new RSASSASigner(unknown))))
                    .isInstanceOf(JwtException.class);
        } finally {
            server.stop(0);
        }
    }

    private static JWTClaimsSet.Builder claims(Instant now) {
        return new JWTClaimsSet.Builder().issuer(ISSUER).subject("subject").audience(AUDIENCE)
                .issueTime(Date.from(now)).expirationTime(Date.from(now.plusSeconds(300)))
                .claim("typ", "Bearer").claim("azp", "cb-cli");
    }

    private static String signed(JWSHeader header, JWTClaimsSet.Builder claims, RSASSASigner signer) throws Exception {
        var token = new SignedJWT(header, claims.build());
        token.sign(signer);
        return token.serialize();
    }
}
