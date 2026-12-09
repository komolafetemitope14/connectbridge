# Metrics image build and packaging

The minimal images contain the patched Prometheus 3.16.0 and PostgreSQL
Exporter 0.21.1 executables. [Original build provenance](provenance.json)
pins the upstream Git commits, builder image, dependency patches and binary
SHA-256 values. [Scratch image provenance](minimal-provenance.json) pins
the Linux amd64 descriptors, filesystem layers, ownership requirements and
packaged files. The [deployed chart lock](../../../../deployment/helm/connectbridge-metrics/files/images.json)
selects the scratch images. `images.json` and `provenance.json` retain
the historical intermediate images. The minimal provenance's report
paths and capture status describe the original local assessment.
The Git repository carries the recipe and checksums. OCI artifacts and
scanner reports are retained locally under ignored paths.

## Reconstruct the artifacts

1. Check out the commits specified in `provenance.json` in dedicated
   working directories. Apply `prometheus.patch` or
   `postgres-exporter.patch` with `git apply` and run `go mod verify`
   using Go 1.27.5 from the pinned builder. Set `GOTOOLCHAIN=local`,
   `GOOS=linux`, `GOARCH=amd64`, `GOAMD64=v1`, `CGO_ENABLED=0` and
   `GOMAXPROCS=2`. Build one executable at a time.
2. For Prometheus, use Node 24.21.0 and pnpm 11.29.0 with the upstream UI
   lockfiles and run `make assets-compress`. Compile `./cmd/prometheus`
   and `./cmd/promtool` with `go build -trimpath -tags netgo,builtinassets`.
   Compile the exporter with `go build -trimpath ./cmd/postgres_exporter`.
   Set `github.com/prometheus/common/version.Version`,
   `.Revision` and `.Branch` with `-ldflags -X`, using the respective
   upstream revision and the local version suffix `-connectbridge.1`.
   All three executables report branch `connectbridge-local`.
   Verify each binary with `go version -m` and the SHA-256 in the build
   record before packaging.
3. For each minimal Dockerfile, construct a separate `rootfs/` with
   the reviewed binaries in `bin/` (mode 0755), and the upstream
   checkout's `LICENSE` and `NOTICE` (0644). Include the single numeric
   identity in `etc/passwd` and `etc/group` as shown below. For
   Prometheus also include `documentation/examples/prometheus.yml`
   at `etc/prometheus/prometheus.yml` and an empty `prometheus/`
   directory. Verify the source file hashes against the packaging record.
4. Extract `/etc/ssl/certs/ca-certificates.crt` from the locked retained
   base for that component. Both retained bases and both original
   patched images yielded the same 222,073-byte bundle, SHA-256
   `e9c7b63ee2623386e9b0a3ee32f499d01a8ea23dc83b8383ddff9f8e749543b7`.
   Keep the upstream certificate notices and review trust-root updates
   when refreshing the bundle. The current images were assessed with
   Trivy's filesystem and image configuration secret scanners.
5. Copy the corresponding minimal Dockerfile into the build context
   as `Dockerfile`. Use Buildx with `--platform linux/amd64 --pull=false
   --network=none --load --tag <local-reference> <context>`.
   For a new release, verify the binary hashes and inspect the
   archived OCI layers. Record the distinct repository, platform and
   configuration digests and run the release gate. The accepted images
   used local, unsigned build records. A byte-identical rebuild from
   clean inputs has not been demonstrated.

```text
etc/passwd: nobody:x:65534:65534:nobody:/nonexistent:/sbin/nologin
etc/group:  nobody:x:65534:
```

The OCI scanner inventory verifies the compressed blob and uncompressed
layer digests before hashing the files. Both images use numeric
UID/GID 65534 and contain no package database. The only packaged
executables are the three verified Go programs. Docker can add runtime
mounts and links such as `/etc/mtab` when starting a container. The
gate inventories the OCI image layers and evaluates Go module coverage
for the executable allowlist. Business and log images retain their OS
package coverage requirement.
