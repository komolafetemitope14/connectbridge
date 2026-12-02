package io.github.komolafetemitope14.connectbridge.inventory;

import java.math.BigDecimal;
import java.util.List;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

final class InventoryCheck {

    private InventoryCheck() {
    }

    record Request(@NotNull @Size(min = 1, max = 100) List<@NotNull @Valid Item> items) {
    }

    record Item(@NotNull @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String productId,
                @NotNull @Min(1) @Max(10000) Integer quantity) {
    }

    record Result(boolean available, List<Availability> items) {
    }

    record Availability(String productId, int requestedQuantity, int availableQuantity,
                        BigDecimal unitPrice, String currency, boolean available) {
    }
}
