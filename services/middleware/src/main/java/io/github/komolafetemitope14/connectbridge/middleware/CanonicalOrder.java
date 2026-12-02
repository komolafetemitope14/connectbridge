package io.github.komolafetemitope14.connectbridge.middleware;

import java.math.BigDecimal;
import java.util.HashSet;
import java.util.List;
import java.util.regex.Pattern;

import io.github.komolafetemitope14.connectbridge.http.ApiFailure;

record CanonicalOrder(String customerId, String currency, List<Order.Item> items) {
    private static final Pattern ID = Pattern.compile("[A-Za-z0-9._-]{1,64}");
    private static final BigDecimal MAX_PRICE = new BigDecimal("99999999999999999.99");

    CanonicalOrder validate() {
        if (!identifier(customerId) || !"USD".equals(currency) || items == null || items.isEmpty()
                || items.size() > 100) {
            throw invalid();
        }
        var ids = new HashSet<String>();
        for (var item : items) {
            if (item == null || !identifier(item.productId()) || !ids.add(item.productId())
                    || item.quantity() < 1 || item.quantity() > 10000 || item.unitPrice() == null
                    || item.unitPrice().signum() < 0 || item.unitPrice().scale() > 2
                    || item.unitPrice().compareTo(MAX_PRICE) > 0) {
                throw invalid();
            }
        }
        return this;
    }

    private static boolean identifier(String value) {
        return value != null && ID.matcher(value).matches();
    }

    static ApiFailure invalid() {
        return new ApiFailure(ApiFailure.Reason.VALIDATION_ERROR);
    }
}
