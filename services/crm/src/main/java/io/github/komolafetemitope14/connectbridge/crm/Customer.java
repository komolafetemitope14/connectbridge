package io.github.komolafetemitope14.connectbridge.crm;

record Customer(String id, String name, Status status) {
    enum Status { ACTIVE, INACTIVE }

    boolean eligible() {
        return status == Status.ACTIVE;
    }
}
