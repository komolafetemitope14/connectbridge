package io.github.komolafetemitope14.connectbridge.http;

import java.time.OffsetDateTime;

import ch.qos.logback.classic.spi.ILoggingEvent;
import org.springframework.boot.json.JsonWriter;
import org.springframework.boot.logging.structured.StructuredLoggingJsonMembersCustomizer;

public final class UtcLogTimestamp implements StructuredLoggingJsonMembersCustomizer<ILoggingEvent> {

    @Override
    public void customize(JsonWriter.Members<ILoggingEvent> members) {
        members.applyingValueProcessor(JsonWriter.ValueProcessor
                .of(String.class, timestamp -> OffsetDateTime.parse(timestamp).toInstant().toString())
                .whenHasUnescapedPath("@timestamp"));
    }
}
