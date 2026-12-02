package io.github.komolafetemitope14.connectbridge.crm;

import java.util.Optional;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class CustomerRepository {

    private final JdbcClient jdbc;

    CustomerRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    Optional<Customer> find(String id) {
        return jdbc.sql("SELECT customer_id, name, status FROM customers WHERE customer_id = :id")
                .param("id", id)
                .query((row, index) -> new Customer(row.getString("customer_id"), row.getString("name"),
                        Customer.Status.valueOf(row.getString("status"))))
                .optional();
    }
}
