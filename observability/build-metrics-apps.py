#!/usr/bin/env python3
"""Replace only the application JAR in each verified Assignment A image."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "security/trivy"))
from assess import Assessment, CHART, findings, read_json, sha256, summary, write_json
from candidates import APPS, PLATFORM, RECIPES, oci_base

RECIPE = RECIPES / "application-metrics.Dockerfile"


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, timeout=30).decode().strip()


def build(assessment, name, tag, base):
    out = assessment.output
    assessment.checkpoint(f"build {name}")
    ref = f"connectbridge-phase13-metrics/{name}:{tag}"
    jar, = (ROOT / "services" / name / "target").glob("*.jar")
    metadata = out / f"build-{name}.json"
    with tempfile.TemporaryDirectory(dir=out, prefix=f"base-{name}-") as directory:
        work = Path(directory)
        layout = work / "base"
        base_config = oci_base(base, work / "base.tar", layout)
        context = work / "jar"
        context.mkdir()
        shutil.copyfile(jar, context / "application.jar")
        with (out / f"build-{name}.log").open("wb") as log:
            subprocess.run(["docker", "buildx", "build", "--platform", PLATFORM, "--load", "--pull=false",
                            "--network=none", "--provenance=false", "--progress=plain", "--metadata-file", metadata,
                            "--build-context", f"verified-base=oci-layout://{layout}@{base['manifest']}",
                            "--build-context", f"application-jar={context}", "-f", RECIPE, "-t", ref, RECIPES],
                           cwd=ROOT, timeout=240, check=True, stdout=log, stderr=log)
    digest = read_json(metadata)["containerimage.digest"]
    source = f"{ref.split(':')[0]}@{digest}"
    with tempfile.TemporaryDirectory(dir=out, prefix=f"verify-{name}-") as directory:
        work = Path(directory)
        config = oci_base(dict(source=source, manifest=digest), work / "image.tar", work / "image")
    for field in ("Config", "Architecture", "Os"):
        args = ("docker", "image", "inspect", "--platform", PLATFORM, "--format", "{{json ." + field + "}}")
        if json.loads(command(*args, base["source"])) != json.loads(command(*args, source)):
            raise RuntimeError(f"{name} changed its runtime {field}")
    installed = command("docker", "run", "--rm", "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
                        "--entrypoint=sha256sum", source, "/app/application.jar").split()[0]
    if f"sha256:{installed}" != sha256(jar):
        raise RuntimeError(f"{name} image JAR differs from the Java 21 verified artifact")
    report_path = out / f"candidate-{name}.json"
    report = assessment.scan(f"candidate-{name}", "image", [
        "--scanners", "vuln,secret", "--image-config-scanners", "secret", "--secret-config", "", "--skip-db-update",
        "--skip-java-db-update", "--pkg-types", "os,library", "--image-src", "docker", "--platform", PLATFORM], source)
    if report["ArtifactName"] != source or report["Metadata"]["ImageID"] not in {digest, config}:
        raise RuntimeError(f"{name} Trivy artifact differs from the verified candidate")
    if findings(report, "Secrets") or any(row["Severity"] in {"HIGH", "CRITICAL"}
                                         for row in findings(report, "Vulnerabilities")):
        raise RuntimeError(f"{name} candidate has blocking findings; review report")
    provenance = dict(candidate=ref, digest_reference=source, manifest=digest, config=config, base_source=base["source"],
                      base_platform_manifest=base["manifest"], base_config=base_config, dockerfile=str(RECIPE.relative_to(ROOT)),
                      dockerfile_sha256=sha256(RECIPE), jar_sha256=sha256(jar), report=report_path.name,
                      report_sha256=sha256(report_path), **summary(report))
    write_json(out / f"provenance-{name}.json", provenance)
    return dict(source=source, manifest=digest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--app", action="append", choices=APPS)
    p.add_argument("--business-base", type=Path, default=CHART / "files/images.json",
                   help="verified base image lock used to reconstruct a historical application candidate")
    p.add_argument("--base-candidate-lock", type=Path, help="retain previously verified application candidates")
    args = p.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+", args.tag):
        p.error("the image tag must be lowercase alphanumeric with optional hyphens")
    os.umask(0o077)
    out = args.output.resolve()
    out.mkdir(parents=True)
    assessment = Assessment(out)
    assessment.database_metadata()
    released = read_json(args.business_base)
    candidates = read_json(args.base_candidate_lock) if args.base_candidate_lock else dict(released)
    for name in args.app or APPS:
        candidates[name] = build(assessment, name, args.tag, released[name])
    write_json(out / "business-images.json", candidates)


if __name__ == "__main__":
    main()
