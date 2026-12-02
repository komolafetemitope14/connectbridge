package io.github.komolafetemitope14.connectbridge.middleware;

import java.time.Duration;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;

final class RetryableDependencyFailure extends RuntimeException {

    final ApiFailure.Reason reason;
    final Duration retryAfter;

    RetryableDependencyFailure(ApiFailure.Reason reason) {
        this(reason, Duration.ZERO);
    }

    RetryableDependencyFailure(ApiFailure.Reason reason, Duration retryAfter) {
        super(reason.name());
        this.reason = reason;
        this.retryAfter = retryAfter;
    }
}
