package io.github.komolafetemitope14.connectbridge.middleware;

import java.util.List;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

record OrderRequest(@NotNull @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String customerId,
                    @NotNull @Size(min = 1, max = 100) List<@NotNull @Valid Item> items) {

    record Item(@NotNull @Pattern(regexp = "[A-Za-z0-9._-]{1,64}") String productId,
                @NotNull @Min(1) @Max(10000) Integer quantity) {
    }
}
