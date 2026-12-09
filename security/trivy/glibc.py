#!/usr/bin/env python3
"""Build narrow USN-9730-1 candidates from locked images and signed Ubuntu packages."""

import argparse
import json
import lzma
import os
from pathlib import Path
import subprocess
import tempfile

from assess import Assessment, ROOT, findings, read_json, run, sha256, summary, write_json
from candidates import PLATFORM, RECIPES, inspect, oci_base

RECIPE = RECIPES / "glibc.Dockerfile"
MIRROR = "https://security.ubuntu.com/ubuntu"
ARCHIVE = "https://archive.ubuntu.com/ubuntu"
KEYRING = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
FIXES = {"noble": "2.39-0ubuntu8.13", "resolute": "2.43-2ubuntu2.8"}
PACKAGES = {"libc-bin", "libc6", "locales", "libc-gconv-modules-extra"}
NAMES = ("grafana", "alloy", "rabbitmq", "crm", "inventory", "billing", "middleware", "kong")
ADVISORY = "CVE-2026-136270"


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def download(filename, path, digest, size):
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        for mirror in (MIRROR, ARCHIVE):
            url = mirror + "/" + filename
            result = subprocess.run(["curl", "-fsSL", "--connect-timeout", "10", "--max-time", "25",
                                     url, "-o", temporary])
            if result.returncode == 0 and temporary.stat().st_size == size and sha256(temporary) == digest:
                temporary.replace(path)
                return url
    raise RuntimeError(f"Unable to download signed Ubuntu package {path.name}")


def packages(directory, suite, version, names):
    release, index = (directory / f"{suite}-{name}" for name in ("InRelease", "Packages.xz"))
    index_path = "main/binary-amd64/Packages.xz"
    for local, remote in ((release, "InRelease"), (index, index_path)):
        if not local.is_file():
            with tempfile.TemporaryDirectory(dir=directory) as work:
                temporary = Path(work) / local.name
                url = f"{MIRROR}/dists/{suite}-security/{remote}"
                subprocess.run(["curl", "-fsSL", "--retry", "1", "--max-time", "45", url, "-o", temporary], check=True)
                temporary.replace(local)
    subprocess.run(["gpgv", "--keyring", KEYRING, release], check=True)
    signed = release.read_text().split("\nSHA256:\n", 1)[1].split("\nSHA512:\n", 1)[0]
    digest, size, _ = next(line.split() for line in signed.splitlines() if line.endswith(" " + index_path))
    require(sha256(index) == "sha256:" + digest and index.stat().st_size == int(size),
            "Package index does not match signed Ubuntu metadata")
    destination = directory / suite
    destination.mkdir(exist_ok=True)
    recorded = directory / f"packages-{suite}.json"
    previous = read_json(recorded) if recorded.is_file() else {}
    evidence = {}
    for stanza in lzma.decompress(index.read_bytes()).decode().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines() if line and not line[0].isspace()
                      and ": " in line)
        name = fields.get("Package")
        if name not in names or fields.get("Version") != version:
            continue
        require(fields.get("Architecture") in {"amd64", "all"} and fields["Filename"].startswith("pool/main/g/glibc/"),
                "Unexpected vendor package path or architecture")
        artifact = destination / Path(fields["Filename"]).name
        digest = "sha256:" + fields["SHA256"]
        size = int(fields["Size"])
        url = previous.get(name, {}).get("url", MIRROR + "/" + fields["Filename"])
        if not artifact.is_file() or artifact.stat().st_size != size or sha256(artifact) != digest:
            url = download(fields["Filename"], artifact, digest, size)
        evidence[name] = dict(file=artifact.name, sha256=digest, version=version,
                              url=url)
    require(set(evidence) == names, f"Missing fixed {suite} packages: {sorted(names - set(evidence))}")
    write_json(recorded, evidence)


def inventory(image):
    output = run("docker", "run", "--rm", "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
                 "--entrypoint=dpkg-query", image, "-W", "-f=${Package}\t${Version}\n")
    return dict(line.split("\t", 1) for line in output.decode().splitlines())


def image_config(image):
    return json.loads(run("docker", "image", "inspect", "--platform", PLATFORM, "--format", "{{json .Config}}", image))


def build(assessment, name, lock, suite, pins, resume):
    out = assessment.output
    assessment.checkpoint(f"build-{name}")
    ref = f"connectbridge-phase13-glibc/{name}:usn-9730-1"
    config = image_config(lock["source"])
    metadata = out / f"build-{name}.json"
    if not resume or not metadata.is_file():
        with tempfile.TemporaryDirectory(dir=out, prefix=f"build-{name}-") as work:
            directory = Path(work)
            layout = directory / "base"
            base_config = oci_base(lock, directory / "source.tar", layout)
            with (out / f"build-{name}.log").open("wb") as log:
                subprocess.run(["docker", "buildx", "build", "--platform", PLATFORM, "--load", "--pull=false",
                                "--provenance=false", "--network=none", "--progress=plain", "--metadata-file", metadata,
                                "--build-context", f"verified-base=oci-layout://{layout}@{lock['manifest']}",
                                "--build-context", f"glibc-packages={out / suite}", "-f", RECIPE, "-t", ref,
                                "--build-arg", f"RUNTIME_USER={config.get('User') or '0'}", "--build-arg",
                                "PACKAGE_PINS=" + " ".join(f"{key}={value}" for key, value in pins.items()),
                                RECIPES], cwd=ROOT, timeout=360, check=True, stdout=log, stderr=log)
            (out / f"base-config-{name}").write_text(base_config + "\n")
    base_config = (out / f"base-config-{name}").read_text().strip()
    meta = read_json(metadata)
    digest = meta["containerimage.digest"]
    source = f"{ref.split(':')[0]}@{digest}"
    require(inspect(source)["digest"] == inspect(ref)["digest"] == digest, "Candidate manifest mismatch")
    with tempfile.TemporaryDirectory(dir=out, prefix=f"verify-{name}-") as work:
        directory = Path(work)
        candidate_config = oci_base(dict(source=source, manifest=digest), directory / "image.tar", directory / "layout")
    before, after = inventory(lock["source"]), inventory(source)
    require(before.keys() == after.keys() and {key: after[key] for key in after if before[key] != after[key]} == pins,
            f"{name} changed packages outside the exact glibc pins")
    expected_config = dict(config, User=config.get("User") or "0")
    require(expected_config == image_config(source), f"{name} changed image runtime settings")

    report = assessment.scan(f"candidate-{name}", "image", [
        "--scanners", "vuln,secret", "--image-config-scanners", "secret", "--secret-config", "",
        "--skip-db-update", "--skip-java-db-update", "--pkg-types", "os,library", "--image-src", "docker",
        "--platform", PLATFORM], source)
    report_path = out / f"candidate-{name}.json"
    require(report["ArtifactName"] == source and source in report["Metadata"]["RepoDigests"]
            and report["Metadata"]["ImageID"] in {digest, candidate_config}, "Candidate scanner identity mismatch")
    require(not any(row["VulnerabilityID"] == ADVISORY for row in findings(report, "Vulnerabilities")),
            f"{name} still reports {ADVISORY}")
    require(not findings(report, "Secrets"), f"{name} has redacted scanner secret findings")
    vendor = read_json(out / f"packages-{suite}.json")
    write_json(out / f"provenance-{name}.json", dict(
        candidate=ref, digest_reference=source, manifest=digest, config=candidate_config,
        base_source=lock["source"], base_platform_manifest=lock["manifest"], base_config=base_config,
        dockerfile=str(RECIPE.relative_to(ROOT)), dockerfile_sha256=sha256(RECIPE), apt_pins=pins,
        vendor_packages={key: vendor[key] for key in pins}, before_versions={key: before[key] for key in pins},
        report=report_path.name, report_sha256=sha256(report_path), **summary(report)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="dedicated directory for candidate artifacts and scans")
    parser.add_argument("--business-base", required=True, type=Path, help="original business lock matching the baseline scan")
    parser.add_argument("--observability-base", required=True, type=Path, help="verified Grafana proposal and Alloy locks")
    parser.add_argument("--baseline", required=True, type=Path, help="directory of the eight original Trivy findings")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / "logs"):
        parser.error("output must be inside the project logs directory")
    out.mkdir(exist_ok=args.resume, parents=True)
    locks = {**read_json(args.business_base), **read_json(args.observability_base)}
    plans = {}
    for name in NAMES:
        report = read_json(args.baseline / f"image-{name}.json")
        suite = {"24.04": "noble", "26.04": "resolute"}[report["Metadata"]["OS"]["Name"]]
        rows = [row for row in findings(report, "Vulnerabilities") if row["VulnerabilityID"] == ADVISORY]
        pins = {row["PkgName"]: row["FixedVersion"] for row in rows}
        require(report["ArtifactName"] == locks[name]["source"] and pins and pins.keys() <= PACKAGES
                and set(pins.values()) == {FIXES[suite]}, f"{name} baseline differs from USN-9730-1 scope")
        plans[name] = (suite, pins)
    require(sum(len(pins) for _, pins in plans.values()) == 21, "Expected 21 existing glibc package rows")
    for suite, version in FIXES.items():
        names = {name for release, pins in plans.values() if release == suite for name in pins}
        packages(out, suite, version, names)
    assessment = Assessment(out)
    assessment.database_metadata()
    if args.resume and (out / "scan-status.json").exists():
        assessment.status = read_json(out / "scan-status.json")
    for name, (suite, pins) in plans.items():
        if args.resume and (out / f"provenance-{name}.json").is_file():
            continue
        assessment.status = [entry for entry in assessment.status if entry["scan"] != f"candidate-{name}"]
        build(assessment, name, locks[name], suite, pins, args.resume)
    assessment.checkpoint("finish")


if __name__ == "__main__":
    main()
