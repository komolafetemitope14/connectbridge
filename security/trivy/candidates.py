#!/usr/bin/env python3
"""Build and scan isolated candidates from verified local OCI content."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from assess import Assessment, CHART, ROOT, read_json, run, summary, write_json

RECIPES = Path(__file__).with_name("candidates")
EVIDENCE = ROOT / "logs/phase12/assignment-b"
APPS = ("crm", "inventory", "billing", "middleware")
NAMES = ("rabbitmq", *APPS, "kong", "keycloak")
PLATFORM = "linux/amd64"


def inspect(reference):
    return json.loads(run("docker", "image", "inspect", "--platform", PLATFORM, "--format",
                          "{{json .Descriptor}}", reference))


def sha(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def oci_base(lock, archive, layout):
    if inspect(lock["source"])["digest"] != lock["manifest"]:
        raise RuntimeError("Local amd64 base differs from the released lock")
    run("docker", "image", "save", "--platform", PLATFORM, "-o", archive, lock["source"])
    with tarfile.open(archive) as source:
        source.extractall(layout, filter="data")
    if not (layout / "oci-layout").is_file():
        raise RuntimeError("Docker export lacks an OCI layout")
    manifest = layout / "blobs/sha256" / lock["manifest"].split(":")[1]
    if sha(manifest) != lock["manifest"]:
        raise RuntimeError("Exported manifest does not match the platform lock")
    descriptor = read_json(manifest)
    for layer in [descriptor["config"], *descriptor["layers"]]:
        digest = layer["digest"]
        path = layout / "blobs/sha256" / digest.split(":")[1]
        if sha(path) != digest:
            raise RuntimeError("Exported base blob failed digest verification")
    return descriptor["config"]["digest"]


def build(assessment, name, tag, lock, pins, resume):
    assessment.checkpoint(f"build-{name}")
    out = assessment.output
    ref = f"connectbridge-phase12-b/{name}:{tag}"
    exists = subprocess.run(["docker", "image", "inspect", ref], capture_output=True, timeout=30)
    resuming = exists.returncode == 0 and resume
    if not resuming and (exists.returncode == 0 or b"No such image" not in exists.stderr):
        raise RuntimeError("Cannot establish that the candidate reference is unused")
    recipe = RECIPES / ("keycloak.Dockerfile" if name == "keycloak" else "ubuntu.Dockerfile")
    args = []
    packages = {}
    if name != "keycloak":
        packages = pins["rabbitmq" if name == "rabbitmq" else "noble"]["packages"]
        user = pins["rabbitmq"]["user"] if name == "rabbitmq" else ("1000:1000" if name == "kong" else "10001:10001")
        args = ["--build-arg", f"RUNTIME_USER={user}", "--build-arg",
                "PACKAGE_PINS=" + " ".join(f"{k}={v}" for k, v in packages.items())]
    metadata = out / f"build-{name}.json"
    with tempfile.TemporaryDirectory(dir=out, prefix=f"base-{name}-") as work:
        path = Path(work)
        layout = path / "layout"
        base_config = oci_base(lock, path / "base.tar", layout)
        if not resuming:
            with (out / f"build-{name}.log").open("wb") as log:
                subprocess.run(["docker", "buildx", "build", "--platform", PLATFORM, "--load", "--pull=false",
                                "--provenance=false", "--progress=plain", "--metadata-file", str(metadata),
                                "--build-context", f"verified-base=oci-layout://{layout}@{lock['manifest']}",
                                "-f", str(recipe), "-t", ref, *args, str(RECIPES)],
                               cwd=ROOT, timeout=660, check=True, stdout=log, stderr=log)
    assessment.checkpoint(f"build-{name}: finished")
    built = read_json(metadata)
    digest = built["containerimage.digest"]
    immutable = f"{ref.split(':')[0]}@{digest}"
    if inspect(immutable)["digest"] != digest or inspect(ref)["digest"] != digest:
        raise RuntimeError(f"{name}: candidate manifest could not be verified")
    with tempfile.TemporaryDirectory(dir=out, prefix=f"candidate-{name}-") as work:
        directory = Path(work)
        config = oci_base(dict(source=immutable, manifest=digest), directory / "image.tar", directory / "layout")

    def verify(report):
        meta = report["Metadata"]
        if (report["ArtifactName"] != immutable or immutable not in meta.get("RepoDigests", [])
                or meta["ImageID"] not in (digest, config)):
            raise RuntimeError("Trivy resolved a different candidate")

    report = assessment.scan(f"candidate-{name}", "image",
                             ["--scanners", "vuln,secret", "--image-config-scanners", "secret",
                              "--secret-config", "", "--skip-db-update", "--skip-java-db-update",
                              "--pkg-types", "os,library", "--image-src", "docker", "--platform", PLATFORM],
                             immutable, verify)
    result = dict(candidate=ref, digest_reference=immutable, manifest=digest, config=config,
                  base_source=lock["source"], base_platform_manifest=lock["manifest"], base_config=base_config,
                  dockerfile=str(recipe.relative_to(ROOT)), dockerfile_sha256=sha(recipe),
                  apt_pins=packages, report=f"candidate-{name}.json",
                  report_sha256=sha(out / f"candidate-{name}.json"), **summary(report))
    write_json(out / f"provenance-{name}.json", result)
    if result["secrets"]:
        raise SystemExit("Candidate scan reported a secret; inspect redacted evidence")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("names", choices=NAMES, nargs="+")
    p.add_argument("--tag", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ").lower())
    p.add_argument("--resume", action="store_true", help="verify and scan an existing build from this run")
    p.add_argument("--base-lock", type=Path, default=CHART / "files/images.json",
                   help="independent verified base inventory for a fresh-checkout reconstruction")
    args = p.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", args.tag) or len(set(args.names)) != len(args.names):
        p.error("provide a unique candidate list and a simple unused tag")
    os.umask(0o077)
    output = EVIDENCE / f"candidates-{args.tag}"
    output.mkdir(parents=True, exist_ok=args.resume)
    assessment = Assessment(output)
    if args.resume and (output / "scan-status.json").exists():
        assessment.status = read_json(output / "scan-status.json")
    assessment.database_metadata()
    pins = read_json(RECIPES / "ubuntu-pins.json")
    locks = read_json(args.base_lock)
    for name in args.names:
        if args.resume and (output / f"provenance-{name}.json").exists():
            continue
        assessment.status = [s for s in assessment.status if s["scan"] != f"candidate-{name}"]
        build(assessment, name, args.tag, locks[name], pins, args.resume)
    assessment.checkpoint("finish")


if __name__ == "__main__":
    main()
