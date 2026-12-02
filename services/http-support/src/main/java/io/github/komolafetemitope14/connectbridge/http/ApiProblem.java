package io.github.komolafetemitope14.connectbridge.http;

import java.net.URI;

import jakarta.servlet.RequestDispatcher;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.HttpStatus;

record ApiProblem(URI type, String title, int status, String detail, String instance,
                  String errorCode, String correlationId) {

    static ApiProblem invalidCorrelation(HttpServletRequest request) {
        return create(HttpStatus.BAD_REQUEST.value(), Kind.VALIDATION,
                "Supply a single valid X-Correlation-ID header.", request);
    }

    static ApiProblem forStatus(int status, HttpServletRequest request) {
        Kind kind = switch (status) {
            case 400 -> Kind.VALIDATION;
            case 401 -> Kind.AUTHENTICATION;
            case 403 -> Kind.AUTHORIZATION;
            case 404 -> Kind.NOT_FOUND;
            case 405 -> Kind.METHOD;
            case 406 -> Kind.NOT_ACCEPTABLE;
            case 409 -> Kind.CONFLICT;
            case 415 -> Kind.MEDIA_TYPE;
            case 429 -> Kind.RATE_LIMIT;
            case 500 -> Kind.INTERNAL;
            case 503 -> Kind.UNAVAILABLE;
            case 504 -> Kind.TIMEOUT;
            default -> status < 500 ? Kind.CLIENT_ERROR : Kind.INTERNAL;
        };
        return create(status, kind, kind.detail, request);
    }

    static ApiProblem forFailure(ApiFailure.Reason reason, HttpServletRequest request) {
        Kind kind = switch (reason) {
            case VALIDATION_ERROR -> Kind.VALIDATION;
            case RESOURCE_NOT_FOUND -> Kind.NOT_FOUND;
            case IDEMPOTENCY_CONFLICT -> Kind.IDEMPOTENCY_CONFLICT;
            case CUSTOMER_INACTIVE -> Kind.CUSTOMER_INACTIVE;
            case INSUFFICIENT_INVENTORY -> Kind.INSUFFICIENT_INVENTORY;
            case DEPENDENCY_CONFIGURATION_ERROR -> Kind.DEPENDENCY_CONFIGURATION_ERROR;
            case DEPENDENCY_UNAVAILABLE -> Kind.UNAVAILABLE;
            case DEPENDENCY_TIMEOUT -> Kind.TIMEOUT;
        };
        return create(reason.status, kind, kind.detail, request);
    }

    private static ApiProblem create(int status, Kind kind, String detail, HttpServletRequest request) {
        String originalPath = (String) request.getAttribute(RequestDispatcher.ERROR_REQUEST_URI);
        String path = originalPath == null ? request.getRequestURI() : originalPath;
        return new ApiProblem(URI.create("urn:connectbridge:problem:" + kind.type), kind.title, status,
                detail, path, kind.code, CorrelationFilter.correlationId(request));
    }

    private enum Kind {
        VALIDATION("validation", "VALIDATION_ERROR", "Request validation failed", "One or more request fields are invalid."),
        AUTHENTICATION("authentication", "AUTHENTICATION_REQUIRED", "Authentication required", "Valid authentication is required."),
        AUTHORIZATION("authorization", "ACCESS_DENIED", "Access denied", "Access to this resource is denied."),
        NOT_FOUND("resource-not-found", "RESOURCE_NOT_FOUND", "Resource not found", "The requested resource was not found."),
        METHOD("method-not-allowed", "METHOD_NOT_ALLOWED", "Method not allowed", "This resource does not support the request method."),
        NOT_ACCEPTABLE("not-acceptable", "NOT_ACCEPTABLE", "Not acceptable", "The requested response representation is unavailable."),
        IDEMPOTENCY_CONFLICT("idempotency-conflict", "IDEMPOTENCY_CONFLICT",
                "Idempotency conflict", "This key already identifies a different request."),
        CUSTOMER_INACTIVE("customer-inactive", "CUSTOMER_INACTIVE",
                "Customer inactive", "The customer is ineligible to place orders."),
        INSUFFICIENT_INVENTORY("insufficient-inventory", "INSUFFICIENT_INVENTORY",
                "Insufficient inventory", "One or more items are unavailable in the requested quantity."),
        DEPENDENCY_CONFIGURATION_ERROR("dependency-configuration-error", "DEPENDENCY_CONFIGURATION_ERROR",
                "Dependency configuration error", "A required dependency returned an incompatible response."),
        CONFLICT("state-conflict", "STATE_CONFLICT", "State conflict", "The request conflicts with the current resource state."),
        MEDIA_TYPE("unsupported-media-type", "UNSUPPORTED_MEDIA_TYPE", "Unsupported media type", "The request media type is not supported."),
        RATE_LIMIT("rate-limit-exceeded", "RATE_LIMIT_EXCEEDED", "Rate limit exceeded", "Too many requests were received."),
        INTERNAL("internal", "INTERNAL_ERROR", "Internal server error", "An unexpected error occurred."),
        UNAVAILABLE("dependency-unavailable", "DEPENDENCY_UNAVAILABLE", "Dependency unavailable", "A required dependency is temporarily unavailable."),
        TIMEOUT("dependency-timeout", "DEPENDENCY_TIMEOUT", "Dependency timeout", "A required dependency did not respond in time."),
        CLIENT_ERROR("request-rejected", "REQUEST_REJECTED", "Request rejected", "The request could not be processed.");

        private final String type;
        private final String code;
        private final String title;
        private final String detail;

        Kind(String type, String code, String title, String detail) {
            this.type = type;
            this.code = code;
            this.title = title;
            this.detail = detail;
        }
    }
}
