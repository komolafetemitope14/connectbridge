# ConnectBridge Kubernetes Infrastructure

## Overview

ConnectBridge uses a locally hosted Kubernetes cluster
provisioned with Kind and Docker.

The cluster provides the container orchestration foundation
for the enterprise middleware and API integration platform.

No public cloud infrastructure is required.

## Implementation Status

- Cluster provisioning: Complete
- Namespace configuration: Complete
- Networking and DNS validation: Complete
- Persistent storage validation: Complete
- Workload deployment and recovery: Complete
- Business application deployment: Pending

## Infrastructure Components

| Component | Version |
|---|---|
| Docker Engine | 29.10.1 |
| Kind | 0.33.0 |
| Kubernetes server | 1.37.0 |
| kubectl | 1.37.3 |
| Kustomize | 5.8.1 |
| Terraform | 1.17.2 |
| Ansible Core | 2.20.1 |
| Helm | 4.3.2 |

## Cluster Architecture

    Local Ubuntu Host
    |
    Docker Engine
    |
    +-- Terraform Managed Resources
    |   +-- Docker Network
    |   +-- Docker Volume
    |
    +-- Kind Kubernetes Cluster
        +-- Control Plane
        +-- API Server
        +-- etcd
        +-- Scheduler
        +-- Controller Manager
        +-- CoreDNS
        +-- Kindnet CNI
        +-- kube-proxy
        +-- Local Path Provisioner
        +-- Application Workloads

## Cluster Configuration

| Property | Configuration |
|---|---|
| Cluster name | connectbridge |
| Kubernetes context | kind-connectbridge |
| Environment | Development |
| Topology | Single node |
| Node name | connectbridge-control-plane |
| Node role | Control plane |
| IP family | IPv4 |
| API server binding | 127.0.0.1 |
| API server port | Dynamically allocated |
| Pod subnet | 10.244.0.0/16 |
| Service subnet | 10.96.0.0/12 |
| Container networking | Kindnet |
| Service networking | kube-proxy |
| Cluster DNS | CoreDNS |
| Storage provisioner | rancher.io/local-path |

The declarative cluster configuration is stored in cluster.yml.

The Kubernetes node image is pinned by version and digest:

    kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5

## Namespace Organization

| Namespace | Responsibility |
|---|---|
| connectbridge-app | Middleware and business applications |
| connectbridge-data | PostgreSQL and persistent data |
| connectbridge-gateway | Kong API Gateway |
| connectbridge-identity | Keycloak identity management |
| connectbridge-messaging | RabbitMQ messaging |
| connectbridge-observability | Grafana, Loki and Alloy |

Namespaces are managed declaratively through
namespaces/namespaces.yml.

Namespaces provide logical resource organization.
They do not independently enforce network isolation.

## Networking Architecture

| Network | Address Range |
|---|---|
| Terraform Docker network | 172.18.0.0/16 |
| Kind Docker network | 172.19.0.0/16 |
| Kubernetes Pod network | 10.244.0.0/16 |
| Kubernetes Service network | 10.96.0.0/12 |
| Single node Pod allocation | 10.244.0.0/24 |

Docker network allocations may change when infrastructure
is recreated.

The Kubernetes API Service uses 10.96.0.1.

CoreDNS uses the Service address 10.96.0.10.

An example planned internal application Service name is:

    postgresql.connectbridge-data.svc.cluster.local

### Networking Validation

The networking experiments verified:

- Pod scheduling and unique IP allocation.
- Namespace-specific DNS search configuration.
- Kubernetes API Service DNS resolution.
- Same-namespace Service name resolution.
- Cross-namespace application name resolution.
- Fully qualified Service DNS resolution.
- Direct Pod IP HTTP connectivity.
- ClusterIP Service connectivity.
- EndpointSlice backend registration.
- Temporary resource cleanup.

All 13 functional networking acceptance tests were
completed across multiple executions.

An initial BusyBox nslookup diagnostic failed for a
partially qualified cross-namespace Service name.

HTTP connectivity using the same name succeeded,
and an absolute DNS A-record query returned the
expected Service IP address.

The functional acceptance criterion was revised
to verify application connectivity and DNS records.

The precise cause of the nslookup discrepancy
was not independently established.

No CoreDNS configuration changes were required.

## Persistent Storage

| Property | Value |
|---|---|
| StorageClass | standard |
| Provisioner | rancher.io/local-path |
| Reclaim policy | Delete |
| Binding mode | WaitForFirstConsumer |
| Volume expansion | Disabled |
| Test volume capacity | 128 MiB |
| Access mode | ReadWriteOnce |

All 12 persistent storage acceptance tests passed.

The storage experiments verified:

- Deferred volume binding.
- Dynamic volume provisioning.
- PVC and PV binding.
- Non-root container write access.
- SHA-256 data integrity verification.
- Persistent data retention after Pod deletion.
- Data recovery using a replacement Pod.
- Read-only volume mount enforcement.
- Temporary storage reclamation.

The Kubernetes local-path storage system is separate
from the Docker volume managed by Terraform.

### Storage Limitations

- Storage is local to the Kubernetes node.
- Data is not replicated across nodes.
- Deleting a PVC can delete its backing volume.
- Deleting the Kind cluster can destroy node-local data.
- Backup restoration has not been validated.
- The default storage directory permissions are permissive.
- Requested capacity is not a verified filesystem quota.

Application-specific ownership and access controls
will be considered during database deployment.

## Workload Deployment and Recovery

The temporary workload experiment used a lightweight
BusyBox HTTP application.

All 14 workload acceptance tests passed across
multiple executions.

Validated capabilities include:

- Declarative Deployment and Service creation.
- Application readiness.
- Service and backend HTTP connectivity.
- Scaling from two replicas to three replicas.
- Scaling back to two replicas.
- Controlled Pod deletion.
- Automatic replacement Pod creation.
- Liveness probe-triggered container restart.
- Rolling application update from v1 to v2.
- Deployment rollback from v2 to v1.
- Temporary resource cleanup.

### Health Probes

| Probe | Responsibility |
|---|---|
| Startup | Determines whether application startup has completed |
| Readiness | Determines whether a Pod should receive traffic |
| Liveness | Detects unhealthy containers and triggers recovery |

### Observed Recovery Results

| Experiment | Observed Interval |
|---|---|
| Automatic Pod recovery | 8 seconds |
| Container recovery and validation | 43 seconds |

These are individual local test observations.

They do not represent production availability
guarantees or measured application downtime.

### Troubleshooting Lessons

An initial recovery assertion included a terminating
Pod after a scale-down operation.

The validation logic was corrected to wait for stable
replicas and exclude terminating resources.

An attempted SIGSTOP failure injection against PID 1
did not trigger the intended container restart.

A subsequent controlled HTTP health-check failure
successfully triggered liveness probe recovery.

These experiments demonstrate the importance of
distinguishing infrastructure failures from failures
in automated test implementation.

## Local Test Image

Temporary validation workloads use BusyBox 1.37.0.

The locally verified platform manifest reference is:

    docker.io/library/busybox@sha256:66a6306db78bf2dbf3487f293aa8d6990d8e506fdffab9cc43fe422becf886e4

The test manifests use imagePullPolicy Never.

A fresh cluster requires the image to be imported
and registered under the expected reference.

An initial Kind image import encountered a missing
content digest.

Recovery used a platform-specific Docker archive,
containerd import and local digest registration.

The local manifest reference should not be assumed
to be the original multi-platform registry digest.

## Security Controls

Implemented development security controls include:

- Kubernetes API binding to the loopback interface.
- Dedicated project kubeconfig.
- Restricted kubeconfig permissions of 600.
- Git exclusion of sensitive runtime files.
- Digest-pinned Kubernetes node image.
- Non-root temporary test containers.
- Disabled container privilege escalation.
- Dropped Linux capabilities.
- RuntimeDefault seccomp configuration.
- Disabled automatic ServiceAccount token mounting.

Application authentication, authorization, secrets
management and vulnerability scanning will be
implemented in subsequent phases.

## Terraform and Ansible Integration

Terraform manages the local Docker resources:

- Network: connectbridge-dev
- Volume: connectbridge-dev-data

Ansible validates the host and Docker infrastructure
and manages project runtime configuration.

Kind manages the Kubernetes node and associated
cluster resources.

These infrastructure responsibilities are separate.

Kubernetes test cleanup must not delete
Terraform-managed networks or volumes.

## Cluster Provisioning

The following provisioning example is intended
only for creating a new cluster.

Do not recreate an existing healthy cluster.

Run from the ConnectBridge project root:

    mkdir -p data/runtime/config
    chmod 750 data/runtime/config

    (
        umask 077
        kind create cluster \
            --name connectbridge \
            --config infrastructure/kind/cluster.yml \
            --kubeconfig data/runtime/config/kubeconfig.yaml \
            --wait 5m
    )

    chmod 600 data/runtime/config/kubeconfig.yaml

## Kubernetes Context Management

Define the following function from the project root:

    k() {
        kubectl \
            --kubeconfig data/runtime/config/kubeconfig.yaml \
            --context kind-connectbridge "$@"
    }

Verify the selected context:

    k config current-context
    k cluster-info
    k get nodes

## Namespace Deployment

Validate the namespace configuration:

    k apply --dry-run=server \
        -f infrastructure/kind/namespaces/namespaces.yml

Apply the namespace configuration:

    k apply \
        -f infrastructure/kind/namespaces/namespaces.yml

    k get namespaces --show-labels

## Operational Commands

### Cluster Health

    k get nodes -o wide
    k get pods -A -o wide
    k get namespaces
    k get --raw='/livez'
    k get --raw='/readyz'

### Networking

    k get services -A
    k get endpointslices -A
    k get deployments -n kube-system
    k get daemonsets -n kube-system

### Storage

    k get storageclass
    k get pv
    k get pvc -A

### Troubleshooting

    k get events -A --field-selector type=Warning
    k describe node connectbridge-control-plane
    k logs -n kube-system deployment/coredns --tail=100

Historical warning events must be interpreted
in the context of the associated experiment.

### Resource Monitoring

    free -h
    df -h /
    uptime
    docker stats connectbridge-control-plane --no-stream

## Verified Infrastructure Baseline

Inspection date: 2026-11-30

| Metric | Observed Result |
|---|---|
| Kubernetes nodes | 1 Ready |
| System Pods | 9 Running and Ready |
| System Pod restarts | 0 |
| Active namespaces | 11 |
| CoreDNS replicas | 2 |
| Remaining test PVs | 0 |
| Remaining test PVCs | 0 |
| API liveness | ok |
| API readiness | ok |
| Host available memory | 5.7 GiB |
| Host available disk | 82 GiB |
| Kubeconfig permissions | 600 |

Resource measurements are point-in-time observations.

## Known Limitations

This infrastructure is intended for local development
and engineering demonstrations.

It does not currently provide:

- Multi-node high availability.
- Control-plane redundancy.
- Node failure recovery.
- Replicated persistent storage.
- Validated disaster recovery.
- Production network isolation.
- Production load balancing.
- Validated production performance guarantees.

Multiple replicas on the same node do not provide
node-level fault tolerance.

Rolling updates and rollback were validated,
but continuous zero-downtime availability
was not measured.

## Next Implementation Phase

The next phase introduces Java 21, Spring Boot,
PostgreSQL and the ConnectBridge business applications.

The Kubernetes infrastructure will subsequently
support Apache Camel, RabbitMQ, Keycloak, Kong,
Helm, Trivy and centralized observability.
