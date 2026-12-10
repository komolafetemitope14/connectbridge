# ConnectBridge — Deferred Technical Verification

## Publication status

ConnectBridge's core application, infrastructure and CI implementation
have undergone local verification.

Final observability vulnerability remediation and release acceptance
remain outstanding.

Resource-intensive verification was deferred because of local hardware
and storage limitations.

Publication of the source repository does not constitute production
security approval.

## Previously completed verification

- 94 Java application regression tests.
- 129 Python verification tests.
- Docker Compose integration verification.
- Kubernetes deployment availability checks.
- Seven Helm render profiles containing 104 resources.
- Kubernetes strict server-side dry-run validation.
- Terraform and Ansible validation.
- Prometheus configuration and rule validation.
- Source and Java security assessment.
- Permanent documentation binary coverage correction.
- Targeted Alloy HTTP compatibility regression tests.

These results describe previously verified source states.
The final published revision requires fresh verification.

## Recommended verification computer

- Linux x86_64.
- 32 GB RAM recommended.
- 8 CPU cores recommended.
- At least 100 GB free SSD storage recommended.
- Docker with Compose and Buildx.
- Java 21 and Maven.
- Python 3.
- Git.
- Go 1.27.5.
- Node.js 24.16.0 and npm 11.13.0.
- Required C/C++ and libsystemd development tools.
- Helm, kubectl, kind, Terraform and Ansible.
- Trivy 0.76.2.

These are recommended resources, not guaranteed minimum requirements.

## Restore Alloy remediation source

The portable remediation patch is stored under:

security/trivy/remediation/alloy/

Verify SHA256SUMS before applying the patch.

Clone the official Grafana Alloy repository at v1.22.1.

Verify upstream commit:

0fa97b293b92927a6003e28ad6643b4ad3cf614f

Apply alloy-v1.22.1.patch using git apply.

Verify both root and collector Go modules.

Run the affected HTTP regression packages before building the binary.

Use the upstream build procedure, including UI generation, required
Beyla assets and appropriate release build flags.

Use a build environment compatible with the target container runtime.

## Outstanding Alloy verification

- Execute all nine remaining HTTP regression packages.
- Resolve any remaining regression failures.
- Compile the complete Alloy binary.
- Verify embedded dependency versions.
- Scan the binary for vulnerabilities.
- Build the candidate container.
- Verify runtime compatibility.
- Scan the complete candidate container.
- Record image identity and build provenance.
- Verify log collection and runtime isolation.

## Outstanding Grafana remediation

- Remediate the remaining high-severity vulnerabilities.
- Investigate unresolved scanner findings.
- Verify the candidate image and bundled components.
- Confirm required Grafana functionality.
- Record build provenance and image digests.
- Perform complete candidate security assessment.

## Security policy

Do not bypass security gates or automatically renew expired exceptions.

The previous Grafana and Alloy exceptions require review.

Do not promote candidate images until their security and runtime
verification requirements are satisfied.

Do not claim final security acceptance from source-only publication.

## Final integration

After successful image remediation:

1. Update verified image locks and provenance.
2. Update runtime verification expectations.
3. Deploy the verified candidate images.
4. Verify observability functionality and isolation.
5. Execute the complete release security assessment.
6. Execute the portable application regression pipeline.
7. Execute the infrastructure validation pipeline.
8. Execute strict Kubernetes API validation.
9. Complete operational acceptance.
10. Verify GitHub Actions results for the final commit.

Only after these checks pass should the release be classified as
fully verified.
