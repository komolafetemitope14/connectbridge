#!/usr/bin/env python3
"""Import and verify the ConnectBridge image lock on the existing Kind node."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
KUBE = ["kubectl", "--kubeconfig", str(ROOT / "data/runtime/config/kubeconfig.yaml"),
        "--context", "kind-connectbridge"]


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def import_platform(tag, ctr, platform):
    save = ["docker", "image", "save", "--platform", platform, tag]
    with subprocess.Popen(save, stdout=subprocess.PIPE) as archive:
        try:
            subprocess.run([*ctr, "images", "import", "--platform", platform, "--digests",
                            "--snapshotter=overlayfs", "-"], stdin=archive.stdout, check=True)
        finally:
            archive.stdout.close()
        if archive.wait() != 0:
            raise subprocess.CalledProcessError(archive.returncode, save)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify only")
    parser.add_argument("--lock", type=Path, default=Path(__file__).with_name("connectbridge") / "files/images.json",
                        help="explicit staged or released image lock")
    parser.add_argument("--platform-import", action="store_true",
                        help="import only the node platform when other OCI index content is absent")
    args = parser.parse_args()
    node = run("kind", "get", "nodes", "--name", "connectbridge")
    if node != "connectbridge-control-plane":
        raise SystemExit("Expected the existing single-node ConnectBridge Kind cluster")
    platform = run(*KUBE, "get", "node", node, "-o",
                   "jsonpath={.status.nodeInfo.operatingSystem}/{.status.nodeInfo.architecture}")
    if platform != "linux/amd64":
        raise SystemExit("The image lock requires a linux/amd64 node")
    runtime = ("docker", "exec", node)
    ctr = (*runtime, "ctr", "-n", "k8s.io")
    lock = json.loads(args.lock.read_text())
    for name, image in lock.items():
        source, manifest = image["source"], image["manifest"]
        tag = f"docker.io/connectbridge-local/{name}:lock-{source.split(':')[-1]}"
        descriptor = json.loads(run("docker", "image", "inspect", "--platform", platform,
                                    "--format", "{{json .Descriptor}}", source))
        if descriptor["digest"] != manifest:
            raise SystemExit(f"{name}: Docker source platform manifest differs from the lock")
        rows = run(*ctr, "images", "ls", "name==" + tag).splitlines()
        if not args.check and len(rows) == 1:
            subprocess.run(["docker", "tag", source, tag], check=True)
            if args.platform_import:
                import_platform(tag, ("docker", "exec", "-i", node, "ctr", "-n", "k8s.io"), platform)
            else:
                subprocess.run(["kind", "load", "docker-image", "--name", "connectbridge", tag], check=True)
            rows = run(*ctr, "images", "ls", "name==" + tag).splitlines()
        if len(rows) != 2 or rows[1].split()[0] != tag:
            raise SystemExit(f"{name}: expected tag missing from containerd")
        target = rows[1].split()[2]
        if target not in {source.split("@", 1)[1], manifest}:
            raise SystemExit(f"{name}: runtime index differs from the lock")
        content = json.loads(run(*ctr, "content", "get", target))
        if target != manifest:
            matching = [item["digest"] for item in content.get("manifests", [])
                        if item.get("platform", {}).get("os") == "linux"
                        and item.get("platform", {}).get("architecture") == "amd64"]
            if matching != [manifest]:
                raise SystemExit(f"{name}: runtime platform manifest differs from the lock")
            content = json.loads(run(*ctr, "content", "get", manifest))
        config = content["config"]["digest"]
        cri = json.loads(run(*runtime, "crictl", "inspecti", tag))["status"]
        if cri["id"] != config or tag not in cri["repoTags"]:
            raise SystemExit(f"{name}: CRI config digest or tag differs from the verified manifest")
        print(f"{source} -> {tag} | target {target} | platform {manifest} | CRI {config}", flush=True)


if __name__ == "__main__":
    main()
