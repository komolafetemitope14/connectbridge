package io.github.komolafetemitope14.connectbridge.crm;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.springframework.stereotype.Service;

@Service
class CustomerService {

    private final CustomerRepository customers;

    CustomerService(CustomerRepository customers) {
        this.customers = customers;
    }

    Customer get(String id) {
        return customers.find(id).orElseThrow(() -> new ApiFailure(ApiFailure.Reason.RESOURCE_NOT_FOUND));
    }
}
