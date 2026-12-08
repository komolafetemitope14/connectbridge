#!/usr/bin/env python3
"""Verify running Kind workloads, image ancestry and persistent claims."""
import argparse
import json
from pathlib import Path
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[2]
kube = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"), "--context", "kind-connectbridge"]
node = ["docker", "exec", "connectbridge-control-plane"]
crt = node + ["ctr", "-n", "k8s.io", "content", "get"]
chart = Path(__file__).resolve().parent / "connectbridge"
images = json.loads((chart / "files/images.json").read_text())
optimized_manifest = yaml.safe_load((chart / "values.yaml").read_text()).get("keycloakOptimizedManifest")


def read(*args):
    return json.loads(subprocess.check_output(args, text=True, timeout=20))


def platform_for(digest, index, manifest):
    descriptor = read(*crt, digest)
    if digest == manifest:
        return descriptor["config"]["digest"]
    children = [entry["digest"] for entry in descriptor.get("manifests", ())
                if entry["digest"] in {index, manifest}]
    child, = children
    return platform_for(child, index, manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restart-baseline", type=Path,
                        help="JSON Pod snapshot from before verification to detect new restarts")
    args = parser.parse_args()
    baseline = {}
    if args.restart_baseline:
        baseline = {pod["uid"]: pod["containers"]
                    for pod in json.loads(args.restart_baseline.read_text()).values()}
    named = {}
    for pod in read(*kube, "get", "pods", "-A", "-o", "json")["items"]:
        ns = pod["metadata"]["namespace"]
        if pod["metadata"]["labels"].get("app.kubernetes.io/part-of") != "connectbridge":
            continue
        spec, status = pod["spec"], pod["status"]
        main, = spec["containers"]
        name = main["name"]
        named[name] = ns
        assert status["phase"] == "Running" and all(x["ready"] for x in status["containerStatuses"]), name
        assert spec["serviceAccountName"] == name and not spec["automountServiceAccountToken"]
        assert spec["securityContext"]["runAsNonRoot"] and spec["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
        optimized_keycloak = name == "keycloak" and bool(optimized_manifest)
        if optimized_keycloak:
            assert optimized_manifest == images["keycloak"]["manifest"]
            assert main["args"] == ["start", "--optimized", "--import-realm"]
            assert {mount["mountPath"] for mount in main["volumeMounts"] if not mount.get("readOnly")} == {
                "/tmp", "/opt/keycloak/data/tmp"}
        root_writable = name == "keycloak" and not optimized_keycloak
        assert main["securityContext"]["readOnlyRootFilesystem"] != root_writable
        assert all(main[x] for x in ("livenessProbe", "startupProbe", "readinessProbe"))
        assert main["resources"]["requests"] and main["resources"]["limits"]
        image_name = "postgresql" if name == "identity-db" else name
        lock = images[image_name]
        index = lock["source"].split("@", 1)[1]
        tag = f"docker.io/connectbridge-local/{image_name}:lock-{index.removeprefix('sha256:')}"
        expected = read(*node, "crictl", "inspecti", tag)["status"]["id"]
        configs = spec["containers"] + spec.get("initContainers", [])
        actual = {c["name"]: c for c in status["containerStatuses"] + status.get("initContainerStatuses", [])}
        prior = baseline.get(pod["metadata"]["uid"], {})
        for container in configs:
            assert container["image"] == tag and container["imagePullPolicy"] == "Never"
            assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
            assert not container["securityContext"]["allowPrivilegeEscalation"]
            current = actual[container["name"]]
            prior_container = prior[container["name"]] if prior else {"restartCount": 0}
            assert current["restartCount"] == prior_container["restartCount"], (
                name, container["name"], current["restartCount"], prior_container["restartCount"]
            )
            previous_termination = current.get("lastState", {}).get("terminated", {}).get("reason")
            assert previous_termination == prior_container.get("previousTermination"), (
                name, container["name"], previous_termination
            )
            digest = current["imageID"].rsplit("@", 1)[-1]
            assert platform_for(digest, index, lock["manifest"]) == expected
        restarts = sum(c["restartCount"] for c in actual.values())
        print(f"PASS {ns}/{name}: Ready, probes, limits, security, restarts={restarts} "
              f"(0 new), config {expected}", flush=True)
        for verb in ("get", "list", "watch"):
            permission = subprocess.run(kube + ["-n", ns, "auth", "can-i", verb, "secrets", "--as",
                                                f"system:serviceaccount:{ns}:{name}"],
                                        capture_output=True, text=True, timeout=10)
            assert permission.returncode == 1 and permission.stdout.strip() == "no", (name, verb)
    assert len(named) == 9, named
    assert all(svc["spec"]["type"] == "ClusterIP" and not svc["spec"].get("externalIPs")
               for svc in read(*kube, "get", "svc", "-A", "-o", "json")["items"]
               if svc["metadata"]["labels"].get("app.kubernetes.io/part-of") == "connectbridge")
    bound = set()
    for claim in read(*kube, "get", "pvc", "-A", "-o", "json")["items"]:
        metadata = claim["metadata"]
        if named.get(metadata["name"]) != metadata["namespace"]:
            continue
        assert claim["status"]["phase"] == "Bound" and metadata["annotations"]["helm.sh/resource-policy"] == "keep"
        bound.add(metadata["name"])
        pv = read(*kube, "get", "pv", claim["spec"]["volumeName"], "-o", "json")
        assert pv["spec"]["persistentVolumeReclaimPolicy"] == "Delete"
        print(f"PASS {metadata['namespace']}/{metadata['name']}: PVC {metadata['uid']}, "
              f"PV {pv['metadata']['name']} Bound, Helm keep, PV Delete")
    assert bound == {"identity-db", "postgresql", "rabbitmq", "middleware"}, bound


if __name__ == "__main__":
    main()
