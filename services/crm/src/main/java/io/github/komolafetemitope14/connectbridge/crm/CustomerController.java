package io.github.komolafetemitope14.connectbridge.crm;

import jakarta.validation.constraints.Pattern;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
class CustomerController {

    private final CustomerService customers;

    CustomerController(CustomerService customers) {
        this.customers = customers;
    }

    @GetMapping("/api/v1/customers/{customerId}")
    CustomerResponse get(@PathVariable @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String customerId) {
        Customer customer = customers.get(customerId);
        return new CustomerResponse(customer.id(), customer.name(), customer.status());
    }

    record CustomerResponse(String customerId, String name, Customer.Status status) {
    }
}
