package io.github.komolafetemitope14.connectbridge.crm;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class CustomerTests {

    @Test
    void onlyActiveCustomersAreEligible() {
        assertThat(new Customer("a", "Active", Customer.Status.ACTIVE).eligible()).isTrue();
        assertThat(new Customer("b", "Inactive", Customer.Status.INACTIVE).eligible()).isFalse();
    }
}
