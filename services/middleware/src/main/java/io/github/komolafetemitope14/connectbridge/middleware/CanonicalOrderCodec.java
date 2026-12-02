package io.github.komolafetemitope14.connectbridge.middleware;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import javax.xml.parsers.ParserConfigurationException;
import javax.xml.stream.XMLOutputFactory;
import javax.xml.stream.XMLStreamException;
import javax.xml.transform.stream.StreamSource;
import javax.xml.validation.Schema;
import javax.xml.validation.SchemaFactory;

import org.springframework.stereotype.Component;
import org.w3c.dom.Element;
import org.xml.sax.SAXException;
import org.xml.sax.SAXParseException;
import org.xml.sax.helpers.DefaultHandler;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.json.JsonMapper;

@Component
class CanonicalOrderCodec {
    private static final int MAX_BYTES = 128 * 1024;
    private final JsonMapper json;
    private final Schema schema;

    CanonicalOrderCodec(JsonMapper json) {
        this.json = json.rebuild().enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();
        var factory = SchemaFactory.newInstance(XMLConstants.W3C_XML_SCHEMA_NS_URI);
        try (var stream = CanonicalOrderCodec.class.getResourceAsStream("/integration/priced-order-v1.xsd")) {
            factory.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
            factory.setProperty(XMLConstants.ACCESS_EXTERNAL_DTD, "");
            factory.setProperty(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
            schema = factory.newSchema(new StreamSource(stream));
        } catch (SAXException | IOException ex) {
            throw new IllegalStateException("Canonical order schema could not be initialized", ex);
        }
    }

    CanonicalOrder readJson(byte[] payload) {
        requireSize(payload);
        try {
            var order = json.readValue(payload, CanonicalOrder.class);
            if (order == null) {
                throw CanonicalOrder.invalid();
            }
            return order.validate();
        } catch (JacksonException ex) {
            throw CanonicalOrder.invalid();
        }
    }

    byte[] json(CanonicalOrder order) {
        return json.writeValueAsBytes(order.validate());
    }

    byte[] xml(CanonicalOrder order) {
        order.validate();
        var output = new ByteArrayOutputStream();
        try {
            var writer = XMLOutputFactory.newDefaultFactory().createXMLStreamWriter(output, "UTF-8");
            try {
                writer.writeStartDocument("UTF-8", "1.0");
                writer.writeStartElement("pricedOrder");
                writer.writeAttribute("version", "1");
                writer.writeAttribute("customerId", order.customerId());
                writer.writeAttribute("currency", order.currency());
                for (var item : order.items()) {
                    writer.writeEmptyElement("item");
                    writer.writeAttribute("productId", item.productId());
                    writer.writeAttribute("quantity", Integer.toString(item.quantity()));
                    writer.writeAttribute("unitPrice", item.unitPrice().toPlainString());
                }
                writer.writeEndElement();
                writer.writeEndDocument();
            } finally {
                writer.close();
            }
            return output.toByteArray();
        } catch (XMLStreamException ex) {
            throw new IllegalStateException("Canonical order could not be written");
        }
    }

    CanonicalOrder readXml(byte[] payload) {
        requireSize(payload);
        var factory = DocumentBuilderFactory.newDefaultInstance();
        factory.setNamespaceAware(true);
        factory.setSchema(schema);
        try {
            factory.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
            factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
            factory.setFeature("http://xml.org/sax/features/external-general-entities", false);
            factory.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
            factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
            factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
            factory.setXIncludeAware(false);
            var parser = factory.newDocumentBuilder();
            parser.setErrorHandler(new DefaultHandler() {
                @Override
                public void error(SAXParseException exception) throws SAXException {
                    throw exception;
                }

                @Override
                public void fatalError(SAXParseException exception) throws SAXException {
                    throw exception;
                }
            });
            Element root = parser.parse(new ByteArrayInputStream(payload)).getDocumentElement();
            var elements = root.getElementsByTagName("item");
            var items = new ArrayList<Order.Item>();
            for (int i = 0; i < elements.getLength(); i++) {
                var item = (Element) elements.item(i);
                items.add(new Order.Item(item.getAttribute("productId"), Integer.parseInt(item.getAttribute("quantity").strip()),
                        new BigDecimal(item.getAttribute("unitPrice").strip())));
            }
            return new CanonicalOrder(root.getAttribute("customerId"), root.getAttribute("currency"),
                    List.copyOf(items)).validate();
        } catch (SAXException | IOException | NumberFormatException ex) {
            throw CanonicalOrder.invalid();
        } catch (ParserConfigurationException ex) {
            throw new IllegalStateException("Secure XML parser could not be initialized");
        }
    }

    private static void requireSize(byte[] payload) {
        if (payload == null || payload.length == 0 || payload.length > MAX_BYTES) {
            throw CanonicalOrder.invalid();
        }
    }
}
