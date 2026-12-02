package io.github.komolafetemitope14.connectbridge.http;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.QueryTimeoutException;
import org.springframework.dao.TransientDataAccessResourceException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.CannotCreateTransactionException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.ServletWebRequest;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

@RestControllerAdvice
final class ApiExceptionHandler extends ResponseEntityExceptionHandler {

    private static final Logger LOG = LoggerFactory.getLogger(ApiExceptionHandler.class);

    @Override
    protected ResponseEntity<Object> handleExceptionInternal(Exception ex, Object body, HttpHeaders headers,
            HttpStatusCode status, WebRequest request) {
        var servletRequest = (ServletWebRequest) request;
        HttpServletResponse response = servletRequest.getResponse();
        if (response != null && response.isCommitted()) {
            return null;
        }
        return problem(status, headers, servletRequest.getRequest());
    }

    @ExceptionHandler(ApiFailure.class)
    ResponseEntity<Object> failure(ApiFailure failure, HttpServletRequest request) {
        return response(ApiProblem.forFailure(failure.reason, request), HttpHeaders.EMPTY);
    }

    @ExceptionHandler({DataAccessResourceFailureException.class, TransientDataAccessResourceException.class,
            CannotCreateTransactionException.class})
    ResponseEntity<Object> databaseUnavailable(HttpServletRequest request) {
        return response(ApiProblem.forFailure(ApiFailure.Reason.DEPENDENCY_UNAVAILABLE, request), HttpHeaders.EMPTY);
    }

    @ExceptionHandler(QueryTimeoutException.class)
    ResponseEntity<Object> databaseTimeout(HttpServletRequest request) {
        return response(ApiProblem.forFailure(ApiFailure.Reason.DEPENDENCY_TIMEOUT, request), HttpHeaders.EMPTY);
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Object> unexpected(HttpServletRequest request) {
        return problem(HttpStatus.INTERNAL_SERVER_ERROR, HttpHeaders.EMPTY, request);
    }

    private ResponseEntity<Object> problem(HttpStatusCode status, HttpHeaders headers,
            HttpServletRequest request) {
        return response(ApiProblem.forStatus(status.value(), request), headers);
    }

    private ResponseEntity<Object> response(ApiProblem problem, HttpHeaders headers) {
        if (problem.status() >= 500) {
            LOG.atError().addKeyValue("errorCode", problem.errorCode()).log("HTTP request failed");
        }
        return ResponseEntity.status(problem.status()).headers(headers)
                .contentType(MediaType.APPLICATION_PROBLEM_JSON).body(problem);
    }
}
