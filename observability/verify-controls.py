#!/usr/bin/env python3
"""Verify the live controls for the exact Phase 13 observability findings."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from types import SimpleNamespace

import yaml

from configure import KUBE, NAMESPACE, ROOT, api_values, kubectl

# The Helm runtime verifier also imports a separate verify.py from Keycloak.
verify = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("verify.py"))))

CHART = ROOT / "deployment/helm/connectbridge-observability"
NODE = "connectbridge-control-plane"
ALLOY_PACKAGES = {
    ("go.opentelemetry.io/collector/config/configgrpc", "v1.70.0"),
    ("go.opentelemetry.io/collector/config/confighttp", "v0.164.0"),
}
APPROVED_LOG_PIPELINE = "2face218d7ec48f3c2f0402635cf370c9b12d400335670bfada0f1b6d617ee35"
REVIEWED_NETWORK_TEMPLATE = "fc86be1b37afb5e28f5439864112229dd0b5f76d664c9cc25b7d7ca8342907de"


def require(condition, description):
    if not condition:
        raise SystemExit(f"FAIL {description}")


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def resources(namespace, kind):
    return json.loads(kubectl(namespace, "get", kind, "-o", "json"))["items"]


def alloy_scan(evidence):
    report_path = evidence / "image-alloy.json"
    image = json.loads((evidence / "observability-images.json").read_text())["alloy"]
    report_bytes = report_path.read_bytes()
    report_sha256 = f"sha256:{checksum(report_bytes)}"
    report = json.loads(report_bytes)
    index = image["source"].split("@sha256:")[1]
    alias = f"docker.io/connectbridge-local/alloy:lock-{index}"
    require(image["source"] == report["ArtifactName"] and image["runtime_tag"] == alias
            and report["Metadata"]["ImageID"] in {f"sha256:{index}", image["platform_manifest"], image["config"]}
            and image["report_sha256"] == report_sha256, "Alloy scan identity differs")
    binary, = [row for row in report["Results"] if row["Target"] == "usr/bin/alloy" and row["Type"] == "gobinary"]
    require(ALLOY_PACKAGES <= {(row["Name"], row.get("Version")) for row in binary["Packages"]},
            "Alloy affected package inventory differs")
    return image


def alloy_identity(evidence, live_evidence, pod):
    candidate = alloy_scan(evidence)
    image = alloy_scan(live_evidence) if live_evidence else candidate
    released = json.loads((CHART / "files/images.json").read_text())["alloy"]
    require(image["source"] == released["source"] and image["platform_manifest"] == released["manifest"],
            "live Alloy evidence differs from the released lock")
    manifest = subprocess.check_output([
        "docker", "exec", NODE, "ctr", "-n", "k8s.io", "content", "get", released["manifest"],
    ], timeout=15)
    require(f"sha256:{checksum(manifest)}" == released["manifest"]
            and json.loads(manifest)["config"]["digest"] == image["config"],
            "live Alloy configuration is not bound to the released platform manifest")
    alias = image["runtime_tag"]

    container, = pod["spec"]["containers"]
    status, = pod["status"]["containerStatuses"]
    require(container["name"] == "alloy" and container["image"] == alias and status["ready"]
            and status["state"].get("running") and pod["spec"]["nodeName"] == NODE,
            "the reviewed Alloy image is not ready on the local Kind node")
    container_id = status["containerID"].removeprefix("containerd://")
    runtime = json.loads(subprocess.check_output(
        ["docker", "exec", NODE, "crictl", "inspect", container_id], timeout=15))["status"]
    require(runtime["id"] == container_id and runtime["image"]["image"] == alias
            and runtime["imageId"] == image["config"], "the running Alloy container has a different CRI digest")

    binary_path = "/usr/bin/alloy"
    binary_sha = kubectl(NAMESPACE, "exec", pod["metadata"]["name"], "--", "sha256sum", binary_path).split()[0]
    if live_evidence:
        candidate_sha = subprocess.check_output([
            "docker", "run", "--rm", "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
            "--entrypoint=sha256sum", candidate["source"], binary_path,
        ], text=True, timeout=20).split()[0]
        require(candidate_sha == binary_sha, "the candidate Alloy binary differs from the reviewed running binary")

    local = (CHART / "files/config.alloy").read_bytes()
    active = kubectl(NAMESPACE, "exec", pod["metadata"]["name"], "--", "cat", "/etc/connectbridge/config.alloy")
    require(checksum(local) == APPROVED_LOG_PIPELINE == checksum(active.encode()),
            "the reviewed log-only Alloy pipeline has changed")
    require(container["args"] == ["run", "--disable-reporting", "--server.http.listen-addr=0.0.0.0:12345",
                                   "--storage.path=/var/lib/alloy", "/etc/connectbridge/config.alloy"]
            and not container.get("command") and not pod["spec"].get("hostNetwork"),
            "Alloy startup options differ from the reviewed log-only workload")
    listeners = kubectl(NAMESPACE, "exec", pod["metadata"]["name"], "--", "cat", "/proc/net/tcp", "/proc/net/tcp6")
    ports = {int(fields[1].rsplit(":", 1)[1], 16) for line in listeners.splitlines()
             if len(fields := line.split()) > 3 and fields[3] == "0A"}
    require(ports == {12345}, "Alloy TCP listeners differ from the reviewed health/debug listener")
    kubectl(NAMESPACE, "exec", pod["metadata"]["name"], "--", "test", "-s",
            "/var/lib/alloy/loki.source.kubernetes.application/positions.yml")
    return {"report_sha256": candidate["report_sha256"], "cri_config": candidate["config"],
            "alloy_runtime_image": alias, "alloy_binary_sha256": f"sha256:{binary_sha}",
            "config_sha256": APPROVED_LOG_PIPELINE}


def isolation(render):
    require(checksum((CHART / "templates/network-policies.yaml").read_bytes()) == REVIEWED_NETWORK_TEMPLATE,
            "the reviewed NetworkPolicy template has changed")
    api = api_values()["kubernetesAPI"]
    reviewed = subprocess.check_output([
        "helm", "template", NAMESPACE, str(CHART), "-n", NAMESPACE,
        "--show-only", "templates/network-policies.yaml", "--set-json", "kubernetesAPI=" + json.dumps(api),
    ], timeout=20)
    def policy_specs(manifest):
        return {row["metadata"]["name"]: row["spec"] for row in yaml.safe_load_all(manifest)
                if row and row["kind"] == "NetworkPolicy"}
    policies = policy_specs(reviewed)
    live = {row["metadata"]["name"]: row["spec"] for row in resources(NAMESPACE, "networkpolicies")}
    require(len(policies) == 5 and policies == live == policy_specs(render),
            "five live NetworkPolicies and their API allowlist must match the reviewed render")
    services = resources(NAMESPACE, "services")
    require({row["metadata"]["name"] for row in services} == {"grafana", "loki"}
            and all(s["spec"]["type"] == "ClusterIP" and not s["spec"].get("externalIPs") for s in services)
            and not resources(NAMESPACE, "ingresses"), "observability has an unexpected Service or Ingress")

    for component, port in (("alloy", 12345), ("grafana", 3000), ("loki", 3100)):
        pod, = verify.pods(component)
        require(not pod["spec"].get("hostNetwork") and not any(p.get("hostPort")
                for c in pod["spec"]["containers"] for p in c.get("ports", [])), "observability uses a host port")
        hosts = [pod["status"]["podIP"]]
        if component != "alloy":
            hosts.append(f"{component}.{NAMESPACE}.svc.cluster.local")
        for host in hosts:
            outcome = kubectl(verify.APP, "exec", "deploy/middleware", "-c", "middleware", "--", "bash", "-ec",
                              'if [[ "$1" == *[a-z]* ]]; then getent hosts "$1" >/dev/null; fi; '
                              'code=0; timeout 3 bash -c \'exec 3<>"/dev/tcp/$1/$2"\' _ "$1" "$2" '
                              '2>/dev/null || code=$?; printf "%s" "$code"', "_", host, str(port))
            require(outcome in ("1", "124"), f"Middleware isolation check failed for {component}")
    return len(policies)


def service_account(namespace, name):
    return [f"--as=system:serviceaccount:{namespace}:{name}", "--as-group=system:authenticated",
            "--as-group=system:serviceaccounts", f"--as-group=system:serviceaccounts:{namespace}"]


def administrative_access():
    verify.rbac()
    common = {
        ("authentication.k8s.io", "selfsubjectreviews", "create"),
        ("authorization.k8s.io", "selfsubjectaccessreviews", "create"),
        ("authorization.k8s.io", "selfsubjectrulesreviews", "create"),
        *(("certificates.k8s.io", "clustertrustbundles", verb) for verb in ("get", "list", "watch")),
    }
    application = {("", "pods/log", "get"), *(("", "pods", verb) for verb in ("get", "list", "watch"))}
    namespaces = sorted(row["metadata"]["name"] for row in resources("default", "namespaces"))
    for namespace in namespaces:
        review = dict(apiVersion="authorization.k8s.io/v1", kind="SelfSubjectRulesReview", spec=dict(namespace=namespace))
        status = json.loads(subprocess.check_output(
            [*KUBE, *service_account(NAMESPACE, "alloy"), "create", "--raw",
             "/apis/authorization.k8s.io/v1/selfsubjectrulesreviews", "-f", "-"],
            input=json.dumps(review), text=True, timeout=15))["status"]
        require(not status.get("incomplete") and not status.get("evaluationError"),
                f"Alloy effective RBAC review is incomplete in {namespace}")
        effective = {(group, resource, verb) for rule in status.get("resourceRules", [])
                     for group in rule["apiGroups"] for resource in rule["resources"] for verb in rule["verbs"]}
        expected = common | (application if namespace == verify.APP else set())
        require(effective <= expected and (namespace != verify.APP or application <= effective),
                f"Alloy has unexpected effective resource permissions in {namespace}")

    middleware = json.loads(kubectl(verify.APP, "get", "deployment", "middleware", "-o", "json"))
    identity = service_account(verify.APP, middleware["spec"]["template"]["spec"]["serviceAccountName"])
    for verb, resource, subresource in (("create", "pods", "exec"), ("create", "pods", "portforward"),
                                        ("get", "secrets", ""), ("patch", "deployments", "")):
        args = [*KUBE, "-n", NAMESPACE, "auth", "can-i", verb, resource, *identity]
        if subresource:
            args.append(f"--subresource={subresource}")
        result = subprocess.run(args, capture_output=True, text=True, timeout=15)
        require((result.returncode, result.stdout.strip()) == (1, "no"),
                f"Middleware has unexpected administrative access to {resource}/{subresource}")
    return len(namespaces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path, help="assessment directory with Alloy image evidence")
    parser.add_argument("--live-alloy-evidence", type=Path,
                        help="use released Alloy evidence when the candidate has the same binary in a new image")
    parser.add_argument("--render", required=True, type=Path, help="reviewed observability Helm render")
    parser.add_argument("--grafana-version", required=True)
    parser.add_argument("--output", type=Path, help="write the gate control evidence after all checks pass")
    args = parser.parse_args()
    render = args.render.read_bytes()
    alloy, = verify.pods("alloy")
    evidence = alloy_identity(args.evidence, args.live_alloy_evidence, alloy)
    evidence["network_policies"] = isolation(render)
    evidence["rbac_namespaces"] = administrative_access()
    grafana, = verify.pods("grafana")
    grafana_status, = grafana["status"]["containerStatuses"]
    require(grafana_status["ready"], "Grafana is not ready")
    evidence["grafana_runtime_image"] = grafana_status["image"]
    forward = runpy.run_path(str(ROOT / "deployment/helm/verify-runtime.py"))["forward"]
    with forward("observability", "grafana", 3001, 3000):
        client = verify.login()
        health = verify.request(client, verify.GRAFANA_URL + "/api/health", 200)
        sources = verify.request(client, verify.GRAFANA_URL + "/api/datasources", 200)
        require(health["version"] == args.grafana_version and health["database"] == "ok"
                and [(s["uid"], s["type"]) for s in sources] == [("connectbridge-loki", "loki")],
                "Grafana version, SQLite health or Loki-only datasource check failed")
    document = json.dumps({**evidence, "status": "verified", "verified_at": datetime.now(timezone.utc).isoformat(),
                           "render_sha256": f"sha256:{checksum(render)}", "grafana_version": args.grafana_version},
                          sort_keys=True)
    if args.output:
        with args.output.open("x") as stream:
            stream.write(document + "\n")
    else:
        print(document)


if __name__ == "__main__":
    main()
