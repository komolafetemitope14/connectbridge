package io.github.komolafetemitope14.connectbridge.http;

import java.io.IOException;
import java.util.UUID;
import java.util.regex.Pattern;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.http.MediaType;
import tools.jackson.databind.json.JsonMapper;

final class CorrelationFilter extends HttpFilter {

    static final String HEADER = RequestCorrelation.HEADER;
    static final String MDC_KEY = "correlationId";
    private static final String REQUEST_ATTRIBUTE = CorrelationFilter.class.getName() + ".id";
    private static final Pattern VALID_ID = Pattern.compile("[A-Za-z0-9._-]{1,128}");
    private static final Logger LOG = LoggerFactory.getLogger(CorrelationFilter.class);
    private static final JsonMapper JSON = JsonMapper.builder().build();

    @Override
    protected void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws IOException, ServletException {
        String id = (String) request.getAttribute(REQUEST_ATTRIBUTE);
        boolean invalid = false;
        if (id == null) {
            var values = request.getHeaders(HEADER);
            String supplied = values.hasMoreElements() ? values.nextElement() : null;
            invalid = supplied != null && (values.hasMoreElements() || !VALID_ID.matcher(supplied).matches());
            id = supplied == null || invalid ? UUID.randomUUID().toString() : supplied;
            request.setAttribute(REQUEST_ATTRIBUTE, id);
        }

        response.setHeader(HEADER, id);
        String previousId = MDC.get(MDC_KEY);
        MDC.put(MDC_KEY, id);
        try {
            if (invalid) {
                LOG.atWarn().addKeyValue("errorCode", "VALIDATION_ERROR")
                        .log("Rejected invalid correlation identifier");
                response.setStatus(HttpServletResponse.SC_BAD_REQUEST);
                response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
                response.getOutputStream().write(JSON.writeValueAsBytes(
                        ApiProblem.invalidCorrelation(request)));
                return;
            }
            LOG.debug("Processing HTTP request");
            chain.doFilter(request, response);
        } finally {
            if (previousId == null) {
                MDC.remove(MDC_KEY);
            } else {
                MDC.put(MDC_KEY, previousId);
            }
        }
    }

    static String correlationId(HttpServletRequest request) {
        return (String) request.getAttribute(REQUEST_ATTRIBUTE);
    }
}
