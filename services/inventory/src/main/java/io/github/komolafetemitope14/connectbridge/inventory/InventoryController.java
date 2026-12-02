package io.github.komolafetemitope14.connectbridge.inventory;

import java.math.BigDecimal;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Pattern;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class InventoryController {

    private final InventoryService inventory;

    InventoryController(InventoryService inventory) {
        this.inventory = inventory;
    }

    @GetMapping("/api/v1/products/{productId}")
    ProductResponse product(@PathVariable @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String productId) {
        var product = inventory.get(productId);
        return new ProductResponse(product.productId(), product.name(), product.availableQuantity(),
                product.unitPrice(), product.currency());
    }

    @PostMapping(path = "/api/v1/inventory/check", consumes = MediaType.APPLICATION_JSON_VALUE)
    InventoryCheck.Result check(@Valid @RequestBody InventoryCheck.Request request) {
        return inventory.check(request.items());
    }

    record ProductResponse(String productId, String name, int availableQuantity, BigDecimal unitPrice,
                           String currency) {
    }
}
