package io.github.komolafetemitope14.connectbridge.inventory;

import java.util.HashSet;
import java.util.List;
import java.util.function.Function;
import java.util.stream.Collectors;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;
import org.springframework.stereotype.Service;

@Service
class InventoryService {

    private final ProductRepository products;

    InventoryService(ProductRepository products) {
        this.products = products;
    }

    Product get(String id) {
        return products.find(id).orElseThrow(() -> new ApiFailure(ApiFailure.Reason.RESOURCE_NOT_FOUND));
    }

    InventoryCheck.Result check(List<InventoryCheck.Item> items) {
        var ids = new HashSet<String>();
        for (var item : items) {
            if (!ids.add(item.productId())) {
                throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
            }
        }

        var found = products.findAll(ids).stream().collect(Collectors.toMap(Product::productId, Function.identity()));
        var availability = items.stream().map(item -> result(item, found.get(item.productId()))).toList();
        return new InventoryCheck.Result(availability.stream().allMatch(InventoryCheck.Availability::available),
                availability);
    }

    private InventoryCheck.Availability result(InventoryCheck.Item item, Product product) {
        if (product == null) {
            return new InventoryCheck.Availability(item.productId(), item.quantity(), 0, null, null, false);
        }
        return new InventoryCheck.Availability(item.productId(), item.quantity(), product.availableQuantity(),
                product.unitPrice(), product.currency(), product.availableQuantity() >= item.quantity());
    }
}
