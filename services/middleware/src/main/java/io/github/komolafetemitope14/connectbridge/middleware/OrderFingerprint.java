package io.github.komolafetemitope14.connectbridge.middleware;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Comparator;
import java.util.HexFormat;

final class OrderFingerprint {

    private OrderFingerprint() {
    }

    static String of(OrderRequest request) {
        var canonical = new StringBuilder("v1\n").append(request.customerId()).append('\n');
        request.items().stream().sorted(Comparator.comparing(OrderRequest.Item::productId))
                .forEach(item -> canonical.append(item.productId()).append(':').append(item.quantity()).append('\n'));
        try {
            byte[] bytes = canonical.toString().getBytes(StandardCharsets.US_ASCII);
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException("SHA-256 is unavailable", ex);
        }
    }
}
