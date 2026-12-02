package io.github.komolafetemitope14.connectbridge.inventory;

import java.math.BigDecimal;

record Product(String productId, String name, int availableQuantity, BigDecimal unitPrice, String currency) {
}
