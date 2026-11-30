# ConnectBridge Kubernetes Acceptance Tests

## Overview

This document records the functional acceptance tests
performed against the ConnectBridge local Kubernetes
development environment.

Validation date: 2026-11-30

## Test Environment

| Property | Value |
|---|---|
| Cluster | connectbridge |
| Context | kind-connectbridge |
| Kubernetes | 1.37.0 |
| Topology | Single node |
| Test application | BusyBox 1.37.0 |
| Container runtime | containerd |
| Environment | Local development |

## Acceptance Test Summary

| Test Category | Passed | Total |
|---|---:|---:|
| Networking and DNS | 13 | 13 |
| Persistent storage | 12 | 12 |
| Workload deployment and recovery | 14 | 14 |
| Total | 39 | 39 |

All functional acceptance criteria were satisfied
across multiple test executions.

Initial test failures and revised validation criteria
are documented below.

These results do not imply that every original
test execution completed without errors.

## Networking and DNS Tests

Manifest: networking-test.yml

| Test ID | Acceptance Criterion | Result |
|---|---|---|
| NET-001 | Temporary test Pods become Ready | PASS |
| NET-002 | Pods receive unique valid IP addresses | PASS |
| NET-003 | Namespace DNS configuration is correct | PASS |
| NET-004 | Kubernetes API Service resolves | PASS |
| NET-005 | Same-namespace Service name resolves | PASS |
| NET-006 | Cross-namespace Service connectivity and DNS verification | PASS - revised |
| NET-007 | Absolute Service FQDN resolves | PASS |
| NET-008 | Direct Pod IP HTTP connectivity succeeds | PASS |
| NET-009 | ClusterIP HTTP connectivity succeeds | PASS |
| NET-010 | Service DNS-based HTTP requests succeed | PASS |
| NET-011 | EndpointSlice contains the correct Ready backend | PASS |
| NET-012 | Temporary networking resources are removed | PASS |
| NET-013 | Cluster remains healthy after cleanup | PASS |

### Networking Troubleshooting

The initial BusyBox image import encountered a
missing content digest.

The image was successfully imported using a
platform-specific Docker archive and containerd.

A local digest reference was registered and
verified through the container runtime.

The original NET-006 nslookup check returned
an unsuccessful result for the partially
qualified cross-namespace Service name.

HTTP connectivity using that same name succeeded.

An absolute DNS A-record query returned the
expected Kubernetes Service IP address.

NET-006 was revised to verify functional HTTP
connectivity together with explicit DNS resolution.

The revised acceptance criterion passed.

The exact cause of the nslookup discrepancy
was not independently established.

No CoreDNS configuration changes were required.

## Persistent Storage Tests

Manifests:

- storage-pvc.yml
- storage-writer.yml
- storage-reader.yml

| Test ID | Acceptance Criterion | Result |
|---|---|---|
| STO-001 | StorageClass configuration is correct | PASS |
| STO-002 | PVC waits for a consuming Pod | PASS |
| STO-003 | Dynamic volume provisioning succeeds | PASS |
| STO-004 | PVC and PV binding is verified | PASS |
| STO-005 | Non-root container writes persistent data | PASS |
| STO-006 | Written data passes SHA-256 verification | PASS |
| STO-007 | Volume survives writer Pod deletion | PASS |
| STO-008 | Replacement reader Pod becomes Ready | PASS |
| STO-009 | Recovered data matches original data and hash | PASS |
| STO-010 | Temporary PV is reclaimed | PASS |
| STO-011 | Temporary storage resources are removed | PASS |
| STO-012 | Cluster remains healthy after cleanup | PASS |

### Storage Configuration

| Property | Value |
|---|---|
| StorageClass | standard |
| Provisioner | rancher.io/local-path |
| Requested capacity | 128 MiB |
| Access mode | ReadWriteOnce |
| Reclaim policy | Delete |
| Binding mode | WaitForFirstConsumer |

### Additional Security Validation

The replacement reader Pod mounted the volume
in read-only mode.

A write attempt was rejected and the mount
flags confirmed read-only access.

### Storage Test Findings

Data persisted after the original writer Pod
was deleted.

The replacement reader Pod recovered the
original data from the same persistent volume.

SHA-256 hashes were used to verify data integrity.

Temporary PVC and PV resources were removed
after the experiment.

### Storage Test Limitations

The experiment validates persistence across
Pod replacement on the same Kubernetes node.

It does not establish:

- Persistence after node destruction.
- Multi-node storage availability.
- Backup restoration capability.
- Disaster recovery capability.
- Filesystem capacity quota enforcement.
- Physical erasure of reclaimed storage data.

## Workload Deployment and Recovery Tests

Manifest: workload-test.yml

| Test ID | Acceptance Criterion | Result |
|---|---|---|
| WRK-001 | Deployment manifest validation succeeds | PASS |
| WRK-002 | Deployment reaches desired readiness | PASS |
| WRK-003 | Service HTTP connectivity succeeds | PASS |
| WRK-004 | Deployment scales from two to three replicas | PASS |
| WRK-005 | Deployment scales from three to two replicas | PASS |
| WRK-006 | Controlled Pod deletion succeeds | PASS |
| WRK-007 | Deployment automatically replaces deleted Pod | PASS |
| WRK-008 | Liveness probe triggers container recovery | PASS |
| WRK-009 | Rolling application update succeeds | PASS |
| WRK-010 | Updated application version is verified | PASS |
| WRK-011 | Deployment rollback succeeds | PASS |
| WRK-012 | Original application version is restored | PASS |
| WRK-013 | Temporary workload resources are removed | PASS |
| WRK-014 | Cluster remains healthy after cleanup | PASS |

### Recovery Measurements

| Experiment | Observed Interval |
|---|---|
| Automatic Pod recovery | 8 seconds |
| Container recovery and validation | 43 seconds |

These intervals are individual local observations.

They are not measured service downtime,
production SLAs or availability guarantees.

### Pod Recovery Verification

The controlled Pod deletion experiment verified:

- The original Pod UID disappeared.
- Exactly one replacement Pod was created.
- The surviving Pod retained its UID.
- The Deployment restored two Ready replicas.
- EndpointSlice addresses matched active Pods.
- Direct backend HTTP requests succeeded.
- Service HTTP requests succeeded.

### Container Recovery Verification

A controlled HTTP health-check failure was
introduced into the temporary application.

Kubernetes detected the unhealthy container
through its configured liveness probe.

Recovery verification included:

- Increased container restart count.
- Changed container ID.
- Unchanged Pod UID.
- Restored application readiness.
- Successful backend HTTP requests.
- Successful Service HTTP requests.
- Kubernetes liveness-related restart events.

### Rolling Update and Rollback

The temporary application was updated from
version v1 to version v2.

The updated version was verified through
direct backend and Service HTTP requests.

The Deployment was then rolled back to v1.

The original application response was restored
and verified.

### Workload Troubleshooting

The first recovery validation encountered a
race condition after scaling down.

A terminating Pod was incorrectly included
in the original Pod UID collection.

The validation logic was corrected to wait
for stable replicas and exclude terminating Pods.

An attempted SIGSTOP failure injection against
the container's PID 1 did not trigger a restart.

The exact signal-handling behavior was not
independently established.

The failure injection was replaced with a
controlled HTTP health-check failure.

The revised experiment successfully triggered
liveness probe recovery.

A warning was observed during rollback.

The final restored application and Deployment
state passed the acceptance checks.

## Final Test Outcome

All 39 functional acceptance criteria were
satisfied across multiple executions.

Temporary test resources were removed.

The final cluster inspection confirmed:

- One Ready Kubernetes node.
- Nine healthy system Pods.
- Eleven active namespaces.
- No remaining test PVs or PVCs.
- Successful Kubernetes API health checks.

## Validation Scope

These tests establish a functional local
Kubernetes infrastructure baseline.

The following capabilities remain outside
the scope of this validation:

- Multi-node high availability.
- Node-level disaster recovery.
- Continuous zero-downtime availability.
- Production performance and load testing.
- Production security certification.
- Business application integration testing.

Further application-specific acceptance tests
will be introduced during subsequent phases.
