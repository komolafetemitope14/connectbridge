package io.github.komolafetemitope14.connectbridge.middleware;

import java.time.Duration;
import java.util.concurrent.ThreadLocalRandom;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
class DependencyRetry {

    private static final Logger LOG = LoggerFactory.getLogger(DependencyRetry.class);

    private final int retries;
    private final long initialDelay;
    private final long maxDelay;
    private final long attemptBudget;

    DependencyRetry(@Value("${connectbridge.dependencies.max-retries}") int retries,
                    @Value("${connectbridge.dependencies.initial-retry-delay}") Duration initialDelay,
                    @Value("${connectbridge.dependencies.max-retry-delay}") Duration maxDelay,
                    BusinessClients clients) {
        if (retries < 0 || retries > 3 || initialDelay.isNegative() || initialDelay.isZero()
                || initialDelay.compareTo(maxDelay) > 0 || maxDelay.compareTo(Duration.ofMinutes(1)) > 0) {
            throw new IllegalArgumentException("Invalid dependency retry configuration");
        }
        this.retries = retries;
        this.initialDelay = initialDelay.toNanos();
        this.maxDelay = maxDelay.toNanos();
        this.attemptBudget = clients.responseTimeout().toNanos();
    }

    <T> T invoke(String dependency, long deadline, Supplier<T> attempt) {
        for (int index = 0; ; index++) {
            ensureTime(deadline);
            try {
                return attempt.get();
            } catch (RetryableDependencyFailure failure) {
                long remaining = deadline - System.nanoTime();
                if (remaining <= 0) {
                    throw new ApiFailure(ApiFailure.Reason.DEPENDENCY_TIMEOUT);
                }
                if (index == retries || remaining <= attemptBudget
                        || failure.retryAfter.compareTo(Duration.ofNanos(remaining - attemptBudget)) >= 0) {
                    throw new ApiFailure(failure.reason);
                }

                long cap = Math.min(initialDelay << index, maxDelay);
                long jitter = ThreadLocalRandom.current().nextLong(cap / 2, cap + 1);
                long delay = Math.max(1, Math.max(jitter, failure.retryAfter.toNanos()));
                if (delay >= remaining - attemptBudget) {
                    throw new ApiFailure(failure.reason);
                }

                LOG.atWarn().addKeyValue("dependency", dependency)
                        .addKeyValue("attempt", index + 2).addKeyValue("errorCode", failure.reason.name())
                        .log("Retrying read-only dependency call");
                try {
                    TimeUnit.NANOSECONDS.sleep(delay);
                } catch (InterruptedException ex) {
                    Thread.currentThread().interrupt();
                    throw new ApiFailure(ApiFailure.Reason.DEPENDENCY_UNAVAILABLE);
                }
                if (deadline - System.nanoTime() < attemptBudget) {
                    ensureTime(deadline);
                    throw new ApiFailure(failure.reason);
                }
            }
        }
    }

    static void ensureTime(long deadline) {
        if (deadline - System.nanoTime() <= 0) {
            throw new ApiFailure(ApiFailure.Reason.DEPENDENCY_TIMEOUT);
        }
    }
}
