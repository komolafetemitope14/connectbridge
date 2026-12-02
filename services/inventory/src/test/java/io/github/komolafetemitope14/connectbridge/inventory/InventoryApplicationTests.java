package io.github.komolafetemitope14.connectbridge.inventory;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.boot.test.web.server.LocalServerPort;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import org.springframework.boot.test.context.SpringBootTest;

@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = "server.address=127.0.0.1"
)
class InventoryApplicationTests {

    @Test
    void contextLoads() {
    }

    @LocalServerPort
    int port;
    private final HttpClient client = HttpClient.newHttpClient();
    private final JsonMapper json = JsonMapper.builder().build();

    @Test
    void retrievesAuthoritativePriceAndRejectsUnknownProduct() throws Exception {
        var known = send("/api/v1/products/PROD-001", null);
        assertThat(known.statusCode()).isEqualTo(200);
        assertThat(json.readTree(known.body()).get("unitPrice").decimalValue()).isEqualByComparingTo("25.00");
        var unknown = send("/api/v1/products/PROD-404", null);
        assertThat(unknown.statusCode()).isEqualTo(404);
        assertThat(json.readTree(unknown.body()).get("errorCode").asString()).isEqualTo("RESOURCE_NOT_FOUND");
    }

    @Test
    void reportsAvailabilityInRequestOrderWithoutChangingStock() throws Exception {
        var response = check("""
                {"items":[{"productId":"PROD-002","quantity":3},{"productId":"PROD-001","quantity":2},
                          {"productId":"PROD-404","quantity":1}]}
                """);
        assertThat(response.statusCode()).isEqualTo(200);
        var result = json.readTree(response.body());
        assertThat(result.get("available").asBoolean()).isFalse();
        var matches = result.get("items");
        assertThat(matches.get(0).get("available").asBoolean()).isFalse();
        assertThat(matches.get(0).get("availableQuantity").asInt()).isEqualTo(2);
        assertThat(matches.get(1).get("available").asBoolean()).isTrue();
        assertThat(matches.get(2).get("availableQuantity").asInt()).isZero();
        assertThat(matches.get(2).get("unitPrice").isNull()).isTrue();
        var second = check("""
                {"items":[{"productId":"PROD-001","quantity":100}]}
                """);
        assertThat(second.statusCode()).isEqualTo(200);
        assertThat(json.readTree(second.body()).get("available").asBoolean()).isTrue();
    }

    @ParameterizedTest
    @ValueSource(strings = {
        "[]", "[null]", "[{\"productId\":\"bad!id\",\"quantity\":1}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":0}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":10001}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":1.5}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":\"1\"}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":1,\"unitPrice\":0}]",
        "[{\"productId\":\"PROD-001\",\"quantity\":1},{\"productId\":\"PROD-001\",\"quantity\":2}]"
    })
    void rejectsInvalidItems(String items) throws Exception {
        var response = check("{\"items\":" + items + "}");
        assertThat(response.statusCode()).isEqualTo(400);
        assertThat(json.readTree(response.body()).get("errorCode").asString()).isEqualTo("VALIDATION_ERROR");
    }

    @Test
    void rejectsMoreThanOneHundredItems() throws Exception {
        String items = java.util.stream.IntStream.range(0, 101)
                .mapToObj(i -> "{\"productId\":\"PROD-" + i + "\",\"quantity\":1}")
                .collect(java.util.stream.Collectors.joining(","));
        assertThat(check("{\"items\":[" + items + "]}").statusCode()).isEqualTo(400);
    }

    private HttpResponse<String> check(String body) throws Exception {
        return send("/api/v1/inventory/check", body);
    }

    private HttpResponse<String> send(String path, String body) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(5)).header("X-Correlation-ID", "inventory-test");
        if (body != null) {
            request.header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(body));
        }
        var response = client.send(request.build(), HttpResponse.BodyHandlers.ofString());
        assertThat(response.headers().allValues("X-Correlation-ID")).containsExactly("inventory-test");
        return response;
    }
}
