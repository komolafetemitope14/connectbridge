package io.github.komolafetemitope14.connectbridge.http;

import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

import jakarta.servlet.DispatcherType;
import jakarta.servlet.ServletException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.slf4j.MDC;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import tools.jackson.databind.json.JsonMapper;

import static io.github.komolafetemitope14.connectbridge.http.CorrelationFilter.HEADER;
import static io.github.komolafetemitope14.connectbridge.http.CorrelationFilter.MDC_KEY;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assertions.fail;

class CorrelationFilterTests {

    private final CorrelationFilter filter = new CorrelationFilter();

    @ParameterizedTest
    @ValueSource(strings = {"a", "Request-42_a.b"})
    void propagatesValidId(String id) throws Exception {
        var request = new MockHttpServletRequest();
        request.addHeader(HEADER, id);
        assertPropagation(request, id);
    }

    @Test
    void acceptsMaximumLength() throws Exception {
        var request = new MockHttpServletRequest();
        String id = "a".repeat(128);
        request.addHeader(HEADER, id);
        assertPropagation(request, id);
    }

    @Test
    void generatesIdAndReusesItOnRedispatch() throws Exception {
        var request = new MockHttpServletRequest();
        var firstResponse = new MockHttpServletResponse();
        var seenId = new AtomicReference<String>();
        filter.doFilter(request, firstResponse, (req, res) -> seenId.set(MDC.get(MDC_KEY)));
        String id = firstResponse.getHeader(HEADER);
        assertThat(UUID.fromString(id).version()).isEqualTo(4);
        assertThat(seenId.get()).isEqualTo(id);
        assertThat(MDC.get(MDC_KEY)).isNull();

        for (DispatcherType type : new DispatcherType[]{DispatcherType.ASYNC, DispatcherType.ERROR}) {
            request.setDispatcherType(type);
            assertPropagation(request, id);
        }
    }

    @ParameterizedTest
    @ValueSource(strings = {"", " ", "bad value", "bad/value", "bad\r\ninput", "café", "first,second"})
    void rejectsInvalidId(String id) throws Exception {
        assertRejected(id);
    }

    @Test
    void rejectsOverlongId() throws Exception {
        assertRejected("a".repeat(129));
    }

    @Test
    void rejectsDuplicateIdsIncludingEqualValues() throws Exception {
        assertRejected("first-id", "second-id");
        assertRejected("same-id", "same-id");
    }

    @Test
    void cleansUpAfterDownstreamExceptionAndOnThreadReuse() throws Exception {
        var request = new MockHttpServletRequest();
        request.addHeader(HEADER, "failing-request");
        assertThatThrownBy(() -> filter.doFilter(request, new MockHttpServletResponse(), (req, res) -> {
            assertThat(MDC.get(MDC_KEY)).isEqualTo("failing-request");
            throw new ServletException("failed");
        })).isInstanceOf(ServletException.class);
        assertThat(MDC.get(MDC_KEY)).isNull();

        var next = new MockHttpServletRequest();
        var response = new MockHttpServletResponse();
        filter.doFilter(next, response, (req, res) ->
                assertThat(MDC.get(MDC_KEY)).isNotEqualTo("failing-request"));
        assertThat(MDC.get(MDC_KEY)).isNull();
    }

    @Test
    void restoresOuterMdcContext() throws Exception {
        MDC.put(MDC_KEY, "outer");
        MDC.put("other", "retained");
        try {
            filter.doFilter(new MockHttpServletRequest(), new MockHttpServletResponse(), (req, res) -> {
                assertThat(MDC.get(MDC_KEY)).isNotEqualTo("outer");
                assertThat(MDC.get("other")).isEqualTo("retained");
            });
            assertThat(MDC.get(MDC_KEY)).isEqualTo("outer");
            assertThat(MDC.get("other")).isEqualTo("retained");
        } finally {
            MDC.clear();
        }
    }

    private void assertPropagation(MockHttpServletRequest request, String id) throws Exception {
        var response = new MockHttpServletResponse();
        filter.doFilter(request, response, (req, res) ->
                assertThat(MDC.get(MDC_KEY)).isEqualTo(id));
        assertThat(response.getHeaders(HEADER)).containsExactly(id);
        assertThat(MDC.get(MDC_KEY)).isNull();
    }

    private void assertRejected(String... supplied) throws Exception {
        var request = new MockHttpServletRequest("GET", "/actuator/health");
        request.addHeader(HEADER, supplied);
        var response = new MockHttpServletResponse();
        filter.doFilter(request, response, (req, res) -> fail("Rejected requests must stop at the filter"));

        String id = response.getHeader(HEADER);
        assertThat(UUID.fromString(id).version()).isEqualTo(4);
        assertThat(response.getStatus()).isEqualTo(400);
        assertThat(response.getContentType()).isEqualTo("application/problem+json");
        String body = response.getContentAsString();
        var problem = JsonMapper.builder().build().readTree(body);
        assertThat(problem.path("correlationId").asString()).isEqualTo(id);
        assertThat(problem.path("errorCode").asString()).isEqualTo("VALIDATION_ERROR");
        assertThat(problem.path("instance").asString()).isEqualTo("/actuator/health");
        assertThat(supplied).allSatisfy(value -> assertThat(id).isNotEqualTo(value));
        assertThat(MDC.get(MDC_KEY)).isNull();
    }
}
