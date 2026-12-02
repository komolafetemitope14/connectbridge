package io.github.komolafetemitope14.connectbridge.middleware;

import java.util.HashSet;
import java.util.List;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

record OrderRequest(@NotNull @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String customerId,
                    @NotNull @Size(min = 1, max = 100) List<@NotNull @Valid Item> items) {

    static void validateUniqueProducts(OrderRequest request) {
        var ids = new HashSet<String>();
        for (var item : request.items()) {
            if (!ids.add(item.productId())) {
                throw new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
            }
        }
    }

    record Item(@NotNull @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String productId,
                @NotNull @Min(1) @Max(10000) Integer quantity) {
    }
}
