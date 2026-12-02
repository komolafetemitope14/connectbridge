package io.github.komolafetemitope14.connectbridge.middleware;

import java.util.List;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class OrderFingerprintTests {

    @Test
    void usesStableVersionedCanonicalRepresentation() {
        var first = new OrderRequest.Item("PROD-100", 2);
        var second = new OrderRequest.Item("PROD-200", 10);
        var request = new OrderRequest("CUST-1", List.of(first, second));
        assertThat(OrderFingerprint.of(request))
                .isEqualTo("559a0090218985bb7126169318234b5d9db30d1c37f5f315a9b5466eb03a49d3")
                .isEqualTo(OrderFingerprint.of(new OrderRequest("CUST-1", List.of(second, first))))
                .isNotEqualTo(OrderFingerprint.of(new OrderRequest("CUST-2", List.of(first, second))));
    }
}
