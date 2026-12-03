package io.github.komolafetemitope14.connectbridge.messaging;

public final class Topology {
    public static final String EVENTS = "connectbridge.events";
    public static final String RETRY = "connectbridge.retry";
    public static final String DEAD = "connectbridge.dlx";

    public enum Flow {
        REQUESTS("billing.requests"), RESULTS("billing.results");

        public final String queue;

        Flow(String queue) {
            this.queue = queue;
        }

        public Flow opposite() {
            return this == REQUESTS ? RESULTS : REQUESTS;
        }
    }

    private Topology() {
    }
}
