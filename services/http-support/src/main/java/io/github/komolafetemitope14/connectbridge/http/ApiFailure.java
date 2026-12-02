package io.github.komolafetemitope14.connectbridge.http;

public final class ApiFailure extends RuntimeException {

    public enum Reason {
        VALIDATION_ERROR(400),
        RESOURCE_NOT_FOUND(404),
        IDEMPOTENCY_CONFLICT(409),
        CUSTOMER_INACTIVE(422),
        INSUFFICIENT_INVENTORY(422),
        DEPENDENCY_CONFIGURATION_ERROR(503),
        DEPENDENCY_UNAVAILABLE(503),
        DEPENDENCY_TIMEOUT(504);

        final int status;

        Reason(int status) {
            this.status = status;
        }
    }

    final Reason reason;

    public ApiFailure(Reason reason) {
        super(reason.name());
        this.reason = reason;
    }
}
