package io.github.komolafetemitope14.connectbridge.inventory;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class ProductRepository {

    private static final String SELECT = """
            SELECT product_id, name, available_quantity, unit_price, currency FROM products
            """;

    private final JdbcClient jdbc;

    ProductRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    Optional<Product> find(String id) {
        return jdbc.sql(SELECT + "WHERE product_id = :id")
                .param("id", id).query(ProductRepository::product).optional();
    }

    List<Product> findAll(Collection<String> ids) {
        return jdbc.sql(SELECT + "WHERE product_id IN (:ids)")
                .param("ids", ids).query(ProductRepository::product).list();
    }

    private static Product product(ResultSet row, int index) throws SQLException {
        return new Product(row.getString("product_id"), row.getString("name"),
                row.getInt("available_quantity"), row.getBigDecimal("unit_price"), row.getString("currency"));
    }
}
