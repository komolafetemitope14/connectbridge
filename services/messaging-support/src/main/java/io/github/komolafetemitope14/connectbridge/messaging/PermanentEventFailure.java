package io.github.komolafetemitope14.connectbridge.messaging;

public final class PermanentEventFailure extends IllegalStateException {
    public PermanentEventFailure(String message) {
        super(message);
    }
}
