package io.github.komolafetemitope14.connectbridge.middleware;

import java.io.ByteArrayOutputStream;
import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.time.Duration;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import javax.net.ssl.SSLException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import io.github.komolafetemitope14.connectbridge.http.RequestCorrelation;
import jakarta.annotation.PreDestroy;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.json.JsonMapper;

import static io.github.komolafetemitope14.connectbridge.http.ApiFailure.Reason.*;

@Component
class BusinessClients {

    private static final int MAX_RESPONSE_BYTES = 128 * 1024;
    private static final BigDecimal MAX_PRICE = new BigDecimal("99999999999999999.99");

    private final URI crm;
    private final URI inventory;
    private final Duration responseTimeout;
    private final Duration overallTimeout;
    private final HttpClient client;
    private final JsonMapper json;

    BusinessClients(@Value("${connectbridge.dependencies.crm-url}") URI crm,
                    @Value("${connectbridge.dependencies.inventory-url}") URI inventory,
                    @Value("${connectbridge.dependencies.connect-timeout}") Duration connectTimeout,
                    @Value("${connectbridge.dependencies.response-timeout}") Duration responseTimeout,
                    @Value("${connectbridge.dependencies.overall-timeout}") Duration overallTimeout,
                    JsonMapper json) {
        this.crm = baseUri(crm);
        this.inventory = baseUri(inventory);
        this.responseTimeout = positive(responseTimeout);
        this.overallTimeout = positive(overallTimeout);
        this.client = HttpClient.newBuilder().connectTimeout(positive(connectTimeout))
                .followRedirects(HttpClient.Redirect.NEVER).build();
        this.json = json;
    }

    CustomerView customer(OrderRequest order, String correlationId, long deadline) {
        var request = request(crm.resolve("/api/v1/customers/" + order.customerId()), correlationId, deadline)
                .GET().build();
        var customer = send(request, deadline, CustomerView.class, true);
        if (!order.customerId().equals(customer.customerId())
                || (!"ACTIVE".equals(customer.status()) && !"INACTIVE".equals(customer.status()))) {
            throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
        }
        return customer;
    }

    InventoryView inventory(OrderRequest order, String correlationId, long deadline) {
        var request = request(inventory.resolve("/api/v1/inventory/check"), correlationId, deadline)
                .header("Content-Type", MediaType.APPLICATION_JSON_VALUE)
                .POST(HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(Map.of("items", order.items()))))
                .build();
        return send(request, deadline, InventoryView.class, false);
    }

    long deadline() {
        return System.nanoTime() + overallTimeout.toNanos();
    }

    Duration responseTimeout() {
        return responseTimeout;
    }

    List<Order.Item> prices(OrderRequest order, InventoryView result) {
        if (result.available() == null || result.items() == null || result.items().size() != order.items().size()) {
            throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
        }
        var byId = new HashMap<String, Availability>();
        for (var item : result.items()) {
            if (item == null || item.productId() == null || byId.put(item.productId(), item) != null) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
        }

        boolean allAvailable = true;
        var prices = new ArrayList<Order.Item>();
        for (var requested : order.items()) {
            var item = byId.get(requested.productId());
            if (item == null || item.available() == null || item.availableQuantity() == null
                    || !requested.quantity().equals(item.requestedQuantity())
                    || item.availableQuantity() < 0
                    || item.available() != (item.availableQuantity() >= requested.quantity())) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
            if (!item.available()) {
                allAvailable = false;
                continue;
            }
            var price = item.unitPrice();
            if (price == null || price.signum() < 0 || price.scale() > 2 || price.compareTo(MAX_PRICE) > 0
                    || !"USD".equals(item.currency())) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
            prices.add(new Order.Item(requested.productId(), requested.quantity(), price));
        }
        if (result.available() != allAvailable) {
            throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
        }
        return List.copyOf(prices);
    }

    private HttpRequest.Builder request(URI target, String correlationId, long deadline) {
        return HttpRequest.newBuilder(target)
                .timeout(Duration.ofNanos(remaining(deadline)))
                .header("Accept", MediaType.APPLICATION_JSON_VALUE)
                .header(RequestCorrelation.HEADER, correlationId);
    }

    private <T> T send(HttpRequest request, long deadline, Class<T> bodyType, boolean customerLookup) {
        var pending = client.sendAsync(request, ignored -> boundedBody());
        HttpResponse<byte[]> response;
        try {
            response = pending.get(remaining(deadline), TimeUnit.NANOSECONDS);
        } catch (TimeoutException ex) {
            throw new RetryableDependencyFailure(DEPENDENCY_TIMEOUT);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new ApiFailure(DEPENDENCY_UNAVAILABLE);
        } catch (ExecutionException ex) {
            if (ex.getCause() instanceof HttpTimeoutException) {
                throw new RetryableDependencyFailure(DEPENDENCY_TIMEOUT);
            }
            if (ex.getCause() instanceof OversizeResponse || ex.getCause() instanceof SSLException
                    || ex.getCause() instanceof java.net.ProtocolException) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
            throw new RetryableDependencyFailure(DEPENDENCY_UNAVAILABLE);
        } finally {
            if (!pending.isDone()) {
                pending.cancel(true);
            }
        }

        int status = response.statusCode();
        if (status == 404 && customerLookup) {
            throw new ApiFailure(RESOURCE_NOT_FOUND);
        }
        if (status == 408 || status == 504) {
            throw new RetryableDependencyFailure(DEPENDENCY_TIMEOUT, retryAfter(response));
        }
        if (status == 429 || status == 500 || status == 502 || status == 503) {
            throw new RetryableDependencyFailure(DEPENDENCY_UNAVAILABLE, retryAfter(response));
        }
        if (status >= 500) {
            throw new ApiFailure(DEPENDENCY_UNAVAILABLE);
        }
        if (status != 200) {
            throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
        }

        try {
            String contentType = response.headers().firstValue("Content-Type").orElse("");
            if (!MediaType.APPLICATION_JSON.isCompatibleWith(MediaType.parseMediaType(contentType))) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
            T body = json.readValue(response.body(), bodyType);
            if (body == null) {
                throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
            }
            return body;
        } catch (IllegalArgumentException | JacksonException ex) {
            throw new ApiFailure(DEPENDENCY_CONFIGURATION_ERROR);
        }
    }

    private static Duration retryAfter(HttpResponse<?> response) {
        var values = response.headers().allValues("Retry-After");
        if (values.size() != 1) {
            return Duration.ZERO;
        }
        String value = values.getFirst().strip();
        if (value.matches("[0-9]+")) {
            try {
                return Duration.ofSeconds(Long.parseLong(value));
            } catch (NumberFormatException ex) {
                return Duration.ofSeconds(Long.MAX_VALUE);
            }
        }

        try {
            Duration delay = Duration.between(Instant.now(),
                    ZonedDateTime.parse(value, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant());
            return delay.isNegative() ? Duration.ZERO : delay;
        } catch (DateTimeParseException ex) {
            return Duration.ZERO;
        }
    }

    private long remaining(long deadline) {
        long nanos = deadline - System.nanoTime();
        if (nanos <= 0) {
            throw new ApiFailure(DEPENDENCY_TIMEOUT);
        }
        return Math.min(responseTimeout.toNanos(), nanos);
    }

    private static HttpResponse.BodySubscriber<byte[]> boundedBody() {
        var bytes = new ByteArrayOutputStream();
        var subscriber = HttpResponse.BodySubscribers.ofByteArrayConsumer(chunk -> chunk.ifPresent(data -> {
            if (data.length > MAX_RESPONSE_BYTES - bytes.size()) {
                throw new OversizeResponse();
            }
            bytes.writeBytes(data);
        }));
        return HttpResponse.BodySubscribers.mapping(subscriber, ignored -> bytes.toByteArray());
    }

    private static URI baseUri(URI uri) {
        if (uri.getHost() == null || uri.getUserInfo() != null || uri.getRawQuery() != null
                || uri.getRawFragment() != null || !List.of("http", "https").contains(uri.getScheme())
                || !List.of("", "/").contains(uri.getPath())) {
            throw new IllegalArgumentException("Invalid business service base URI");
        }
        return uri;
    }

    private static Duration positive(Duration timeout) {
        if (timeout.isNegative() || timeout.isZero() || timeout.compareTo(Duration.ofMinutes(1)) > 0) {
            throw new IllegalArgumentException("Invalid business service timeout");
        }
        return timeout;
    }

    @PreDestroy
    void close() {
        client.shutdownNow();
    }

    record CustomerView(String customerId, String name, String status) {
    }

    record InventoryView(Boolean available, List<Availability> items) {
    }

    private record Availability(String productId, Integer requestedQuantity, Integer availableQuantity,
                                BigDecimal unitPrice, String currency, Boolean available) {
    }

    private static final class OversizeResponse extends RuntimeException {
    }
}
