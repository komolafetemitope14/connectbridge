# ConnectBridge - REST API Contracts

## 1. Purpose

This document defines the proposed REST API contracts
for ConnectBridge application services.

Status: Proposed implementation design.

Related documentation:

- [Application Architecture](application-architecture.md)
- [System Architecture](architecture.md)
- [Functional Requirements](functional-requirements.md)
- [Non-Functional Requirements](non-functional-requirements.md)

## 2. API Standards

Business endpoints shall use the /api/v1 prefix.

JSON shall be the initial request and response format.

XML support and message transformation shall be
introduced during Apache Camel integration.

Field names shall use camelCase.

Timestamps shall use ISO 8601 UTC representations.

Monetary calculations shall use Java BigDecimal
rather than floating-point arithmetic.

The initial simulated business currency shall be USD.

Database entities shall not be exposed directly
through API responses.

## 3. Request and Response Headers

| Header | Requirement |
|---|---|
| Content-Type | application/json for JSON request bodies |
| Accept | application/json for normal business responses |
| X-Correlation-ID | Optional incoming correlation identifier |
| Idempotency-Key | Required for order submission |
| Authorization | Bearer token after Keycloak integration |
| Location | Order status URI for accepted orders |

A missing correlation identifier shall be generated.

Correlation identifiers shall be validated before use
and propagated across related service operations.

Correlation identifiers shall be returned in response
headers and included in structured error responses.

Idempotency keys shall not be used as authentication
credentials or substitutes for correlation identifiers.

## 4. CRM Service Contract

Local development address:

    http://127.0.0.1:8081

Endpoint:

    GET /api/v1/customers/{customerId}

Example successful response:

    {
      "customerId": "CUST-001",
      "name": "Example Enterprise",
      "status": "ACTIVE"
    }

Response status: HTTP 200 OK.

An unknown customer shall return HTTP 404.

An inactive customer may be retrieved successfully,
but shall not be eligible for order processing.

The middleware shall enforce customer eligibility
before accepting an order.

All customer records shall contain simulated data.

## 5. Inventory Service Contract

Local development address:

    http://127.0.0.1:8082

Product retrieval endpoint:

    GET /api/v1/products/{productId}

Example successful response:

    {
      "productId": "PROD-001",
      "name": "Example Product",
      "availableQuantity": 100,
      "unitPrice": 25.00,
      "currency": "USD"
    }

Response status: HTTP 200 OK.

An unknown product shall return HTTP 404.

Availability validation endpoint:

    POST /api/v1/inventory/check

Example request:

    {
      "items": [
        {
          "productId": "PROD-001",
          "quantity": 2
        }
      ]
    }

Example successful response:

    {
      "available": true,
      "items": [
        {
          "productId": "PROD-001",
          "requestedQuantity": 2,
          "availableQuantity": 100,
          "unitPrice": 25.00,
          "currency": "USD",
          "available": true
        }
      ]
    }

Response status: HTTP 200 OK.

A valid availability check may return available=false.

Unavailable products and insufficient quantities
shall be identified in the availability result. A product missing from
a batch check is reported with zero available units, null price and
currency, and `available: false`. Direct lookup returns HTTP 404.
Batch results preserve request item order.

Malformed requests shall return HTTP 400.

Availability validation shall not reserve, allocate
or decrement inventory.

## 6. Billing Service Contract

Local development address:

    http://127.0.0.1:8083

Invoice retrieval endpoint:

    GET /api/v1/invoices/{invoiceId}

Requires a bearer access token with audience `cb-billing-api` and
permission `invoice:read`. The operations inspector is the only local
identity granted this permission. Order owners receive the invoice
reference through their Middleware order response.

Example successful response:

    {
      "invoiceId": "INV-001",
      "orderId": "ORD-001",
      "customerId": "CUST-001",
      "totalAmount": 50.00,
      "currency": "USD",
      "status": "ISSUED",
      "createdAt": "2026-11-30T12:00:00Z"
    }

Response status: HTTP 200 OK.

An unknown invoice shall return HTTP 404.

Invoice creation shall be driven by validated billing
events during RabbitMQ integration.

The initial design shall not expose a public invoice
creation endpoint.

Invoice creation shall be protected by a unique
order identifier and idempotent processing.

The billing service shall simulate invoice generation
without processing real payments.

## 7. Middleware Order Submission Contract

Local development address:

    http://127.0.0.1:8084

Endpoint:

    POST /api/v1/orders

Required request headers:

    Content-Type: application/json
    Idempotency-Key: example-order-key-001

Optional request header:

    X-Correlation-ID: example-correlation-001

Submission requires a bearer token for `cb-orders-api` with `orders-submit`.

Example request:

    {
      "customerId": "CUST-001",
      "items": [
        {
          "productId": "PROD-001",
          "quantity": 2
        }
      ]
    }

Example accepted response:

    {
      "orderId": "ORD-001",
      "status": "PENDING_BILLING",
      "correlationId": "example-correlation-001"
    }

Response status: HTTP 202 Accepted.

Example response header:

    Location: /api/v1/orders/ORD-001

HTTP 202 shall only be returned after the order
and pending outbox event are durably committed.

The response shall not imply successful billing.

Clients shall not provide authoritative product
prices or calculated order totals.

Prices shall be obtained from the Inventory service
and captured in the accepted order.

## 8. Middleware Order Status Contract

Endpoint:

    GET /api/v1/orders/{orderId}

Example completed order response:

    {
      "orderId": "ORD-001",
      "customerId": "CUST-001",
      "status": "COMPLETED",
      "items": [
        {
          "productId": "PROD-001",
          "quantity": 2,
          "unitPrice": 25.00
        }
      ],
      "totalAmount": 50.00,
      "currency": "USD",
      "invoiceId": "INV-001",
      "correlationId": "example-correlation-001",
      "createdAt": "2026-11-30T12:00:00Z",
      "updatedAt": "2026-11-30T12:00:05Z"
    }

Response status: HTTP 200 OK.

An unknown order shall return HTTP 404.

The invoiceId field may be null before successful
billing completion.

Order retrieval requires `cb-orders-api`, `orders-read-own` and matching ownership. An authenticated order reader receives HTTP 404 for an out-of-scope order.

Identifiers and timestamps in these examples are
illustrative and do not represent executed requests.

## 9. Request Validation Rules

Initial application validation constraints:

| Field | Rule |
|---|---|
| customerId | Required, 1 to 64 characters |
| productId | Required, 1 to 64 characters |
| items | Required, 1 to 100 entries |
| quantity | Integer between 1 and 10000 |
| Idempotency-Key | Required, 1 to 128 characters |
| X-Correlation-ID | Optional, 1 to 128 characters |

Identifiers shall use ASCII letters, digits,
hyphens, underscores or periods.

Whitespace-only identifiers shall be rejected.

Duplicate product identifiers within one order
shall be rejected.

Unknown JSON fields in order requests shall be
rejected to avoid ambiguous request interpretation.

Customer existence and eligibility shall be
validated through the CRM service.

Product existence and availability shall be
validated through the Inventory service.

The middleware shall calculate order totals using
validated quantities and authoritative prices.

## 10. Idempotency Contract

Each order submission shall include exactly one idempotency key.
Repeated header lines and comma-combined values are invalid.

Idempotency keys are scoped to the verified issuer, subject and authorized
party from the access token. Renewing the token retains the same scope.
Historical development-only keys remain outside all authenticated scopes.

The middleware shall associate the key with a
deterministic fingerprint of the validated request.

Equivalent requests shall produce equivalent
fingerprints regardless of JSON property ordering.

The same key and equivalent request shall return
the existing accepted order without creating
another order or billing event.

An accepted request replay shall return HTTP 202
with the original acceptance representation and
the same order status URI.

Clients shall use the status endpoint to obtain
the current transaction state.

The same key with a different request fingerprint
shall return HTTP 409 Conflict.

Database uniqueness constraints shall enforce
idempotency under concurrent submissions.

The accepted order, idempotency record and pending
outbox event shall be committed atomically.

Failed requests that never commit an accepted
order shall not create a successful acceptance record.

Idempotency records shall be retained throughout
the initial demonstration and testing lifecycle.

An expiration policy shall be designed separately
before production use.

## 11. HTTP Response Conventions

| Status | Meaning |
|---|---|
| 200 | Successful retrieval or availability check |
| 202 | Durable order acceptance |
| 400 | Malformed request or invalid input |
| 401 | Missing or invalid authentication |
| 403 | Insufficient permissions |
| 404 | Requested resource not found |
| 409 | Conflicting idempotency key |
| 415 | Unsupported media type |
| 422 | Business validation failure |
| 429 | Request rate limit exceeded |
| 500 | Unexpected application failure |
| 503 | Required dependency unavailable |
| 504 | Upstream dependency timeout |

An unavailable message broker shall not invalidate
an order that has already been durably accepted.

Pending outbox events shall remain available for
subsequent publication.

A failed database transaction shall never produce
a successful order acceptance response.

## 12. Structured Error Contract

Application-generated errors shall follow the
RFC 9457 Problem Details structure.

Error response media type:

    application/problem+json

Example validation error:

    {
      "type": "urn:connectbridge:problem:validation",
      "title": "Request validation failed",
      "status": 400,
      "detail": "One or more request fields are invalid.",
      "instance": "/api/v1/orders",
      "errorCode": "VALIDATION_ERROR",
      "correlationId": "example-correlation-001",
      "errors": [
        {
          "field": "items[0].quantity",
          "message": "Quantity must be positive"
        }
      ]
    }

Error responses shall not expose stack traces,
database statements, credentials or internal
infrastructure details.

Gateway-generated errors may require additional
normalization during gateway integration.

## 13. Health and Readiness Contracts

Each application shall expose:

    GET /actuator/health
    GET /actuator/health/liveness
    GET /actuator/health/readiness

Example healthy response:

    {
      "status": "UP"
    }

Healthy endpoints shall return HTTP 200.

Unhealthy or unready endpoints shall return HTTP 503
according to their configured health status mapping.

Liveness shall not depend on external databases
or remote business services.

Readiness shall reflect the dependencies required
for the application's defined operating mode.

Detailed health information shall not be exposed
to unauthorized external clients.

## 14. Security and Exposure

The middleware order endpoints shall be the initial
external business API surface exposed through Kong.

CRM, Inventory and Billing interfaces shall remain
internal to the application environment.

Direct local development access shall use loopback
binding where practical.

Authentication and authorization shall be integrated
using Keycloak during the designated security phase.

Management endpoints shall not be exposed through
the external gateway without explicit authorization.

Development-only unauthenticated interfaces shall
not be exposed to external networks.

## 15. Contract Validation

API contracts shall be validated through:

- Controller tests.
- Request validation tests.
- Service layer tests.
- HTTP integration tests.
- Duplicate submission tests.
- Concurrent idempotency tests.
- Dependency failure tests.
- Authentication and authorization tests.
- End-to-end order processing tests.

This document defines proposed behavior.

Successful implementation and testing shall be
recorded separately from the contract design.

Machine-readable OpenAPI definitions may be
introduced after the initial contracts stabilize.


## Local operations API

`GET /api/v1/operations/dead-letters/{flow}` requires `operations-inspect`.
`POST /api/v1/operations/dead-letters/{flow}/replay` requires `messaging-replay`
and a JSON body with an `eventId` UUID and a nonempty operational `reason`
of up to 240 characters. Both require a bearer token for `cb-orders-api`.
The supported flows are `requests` and `results`.

The HTTP 200 response contains an operation `status` and, when available,
`eventId` and `eventType`. `ACK_SENT` records replay confirmation and the
original acknowledgement being sent. `EMPTY`, `HEAD_MISMATCH`,
`INVALID_HEAD` and unconfirmed publisher outcomes merit investigation.
The audit actor derives from the verified token, and the caller supplies no
actor field.

When Middleware cannot acquire an internal machine token, a dependency
failure can return HTTP 503 or HTTP 504. It does not accept an order or
consume its idempotency key in this case. A missing, expired or unverifiable
caller token instead returns HTTP 401 with a Bearer challenge.
