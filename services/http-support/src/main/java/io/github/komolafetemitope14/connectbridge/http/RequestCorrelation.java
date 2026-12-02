package io.github.komolafetemitope14.connectbridge.http;

import jakarta.servlet.http.HttpServletRequest;

public final class RequestCorrelation {

    public static final String HEADER = "X-Correlation-ID";

    private RequestCorrelation() {
    }

    public static String from(HttpServletRequest request) {
        return CorrelationFilter.correlationId(request);
    }
}
