package io.github.komolafetemitope14.connectbridge.messaging;

public interface EventHandler<T> {
    Class<T> eventClass();

    void process(T event);
}
