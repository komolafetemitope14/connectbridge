#!/usr/bin/env python3
"""Collect the local ConnectBridge security baseline without applying a release gate."""
import argparse
from collections import Counter
from configparser import ConfigParser
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import yaml
from source_binary import APPROVED, source_bytes, binary_record

ROOT = Path(__file__).resolve().parents[2]
HELM = ROOT / "deployment/helm"
CHART = HELM / "connectbridge"
OBSERVABILITY_CHART = HELM / "connectbridge-observability"
OBSERVABILITY_BINARIES = {"alloy": "usr/bin/alloy", "grafana": "usr/share/grafana/bin/grafana", "loki": "usr/bin/loki"}
METRICS_CHART = HELM / "connectbridge-metrics"
METRICS_PROVENANCE = Path(__file__).with_name("candidates") / "metrics"
METRICS_IMAGE_SCANS = ("image-prometheus", "image-postgres-exporter")
METRICS_IMAGE_EVIDENCE = ("databases.json", "metrics-filesystem-coverage.json", "metrics-images.json",
                          "metrics-image-identities.log",
                          *(f"{name}.{extension}" for name in METRICS_IMAGE_SCANS for extension in ("json", "log")))
METRICS_IMAGE_FLAGS = [
    "--scanners", "vuln,secret", "--image-config-scanners", "secret", "--secret-config", "",
    "--skip-db-update", "--skip-java-db-update", "--pkg-types", "os,library",
    "--image-src", "docker", "--platform", "linux/amd64",
]
CACHE = ROOT / "logs/trivy-cache"
EVIDENCE = ROOT / "logs/phase12/assignment-a"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
SCOPES = ("images", "java", "source", "config", "observability", "metrics")


def run(*args, cwd=ROOT, env=None, stderr=None):
    return subprocess.check_output(args, cwd=cwd, env=env, stderr=stderr, timeout=660)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def read_json(path):
    return json.loads(path.read_text())


def sha256(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def business_chart_hashes():
    return {str(path.relative_to(CHART)): sha256(path)
            for path in sorted(CHART.rglob("*")) if path.is_file()
            and path != CHART / "files/images.json"}


def observability_chart_hashes():
    return {str(path.relative_to(OBSERVABILITY_CHART)): sha256(path)
            for path in sorted(OBSERVABILITY_CHART.rglob("*")) if path.is_file()
            and path != OBSERVABILITY_CHART / "files/images.json"}


def metrics_chart_hashes():
    return {str(path.relative_to(METRICS_CHART)): sha256(path)
            for path in sorted(METRICS_CHART.rglob("*")) if path.is_file()
            and path != METRICS_CHART / "files/images.json"}


def runtime_image_records(output):
    for line in output.splitlines():
        yield re.fullmatch(
            r"(\S+) -> (\S+) \| target (sha256:[a-f0-9]{64}) \| platform (sha256:[a-f0-9]{64})"
            r" \| CRI (sha256:[a-f0-9]{64})", line).groups()


def source_inventory():
    def listed(*flags):
        return {Path(os.fsdecode(p)) for p in run("git", "ls-files", "-z", *flags).split(b"\0") if p}

    return listed("--cached"), listed("--others", "--exclude-standard")


def findings(report, field):
    return [item for result in report.get("Results", []) for item in result.get(field, [])]


def summary(report):
    vulns = findings(report, "Vulnerabilities")
    counts = Counter(v.get("Severity", "UNKNOWN") for v in vulns)
    fixed = sum(bool(v.get("FixedVersion")) for v in vulns)
    failed = Counter(x["Severity"] for x in findings(report, "Misconfigurations") if x["Status"] == "FAIL")
    return dict(severity={s: counts[s] for s in SEVERITIES}, fix_listed=fixed,
                no_fix_listed=len(vulns) - fixed, secrets=len(findings(report, "Secrets")),
                misconfiguration_failures={s: failed[s] for s in SEVERITIES},
                targets=[{**{k: result.get(k) for k in ("Target", "Class", "Type")},
                          "packages": len(result.get("Packages", []))}
                         for result in report.get("Results", [])])


class Assessment:
    def __init__(self, output):
        self.output = output
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("TRIVY_")}
        self.env["TMPDIR"] = str(output)
        self.env["GOMAXPROCS"] = "2"
        self.env["GOMEMLIMIT"] = "768MiB"
        self.status = []
        self.initial_oom = self.checkpoint("start")

    def checkpoint(self, label):
        memory = {key: int(value.split()[0]) for key, value in
                  (line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())}
        counters = {key: int(value) for key, value in
                    (line.split() for line in Path("/proc/vmstat").read_text().splitlines())}
        pressure = Path("/proc/pressure/memory").read_text().splitlines()
        disk = shutil.disk_usage(self.output).free
        row = dict(time=datetime.now(timezone.utc).isoformat(), step=label,
                   available_mib=memory["MemAvailable"] // 1024,
                   swap_used_mib=(memory["SwapTotal"] - memory["SwapFree"]) // 1024,
                   disk_free_mib=disk // (1024 * 1024), memory_psi=pressure,
                   **{k: counters[k] for k in ("oom_kill", "pswpin", "pswpout")})
        with (self.output / "resources.jsonl").open("a") as log:
            log.write(json.dumps(row) + "\n")
        full_avg10 = float(pressure[1].split()[1].split("=")[1])
        if (row["available_mib"] < 1024 or row["disk_free_mib"] < 3072 or full_avg10 >= 5
                or counters["oom_kill"] > getattr(self, "initial_oom", counters["oom_kill"])):
            raise SystemExit(f"Resource pressure at {label}; see resources.jsonl")
        return counters["oom_kill"]

    def scan(self, name, command, flags, target, verify=None):
        self.checkpoint(name)
        limits = [] if command == "config" else ["--no-progress", "--parallel", "2", "--offline-scan"]
        args = ["trivy", "--config", "", "--cache-dir", str(CACHE), command,
                "--skip-version-check", "--disable-telemetry", *limits, "--timeout", "8m",
                "--ignorefile", "", "--format", "json", "--exit-code", "0", *flags, str(target)]
        try:
            with (self.output / f"{name}.log").open("wb") as log:
                report = json.loads(subprocess.check_output(
                    args, cwd=ROOT, env=self.env, stderr=log, timeout=540))
            if verify:
                verify(report)
            report.get("Metadata", {}).pop("ImageConfig", None)
            for result in report.get("Results", []):
                for secret in result.get("Secrets", []):
                    # Allow only location and rule metadata into the persisted report.
                    safe = {k: secret[k] for k in
                            ("RuleID", "Category", "Severity", "StartLine", "EndLine") if k in secret}
                    secret.clear()
                    secret.update(safe)
            write_json(self.output / f"{name}.json", report)
        except (subprocess.SubprocessError, ValueError, RuntimeError) as error:
            self.status.append(dict(scan=name, status="failed", error=type(error).__name__))
            write_json(self.output / "scan-status.json", self.status)
            raise RuntimeError(f"{name} failed ({type(error).__name__}); see its scanner log") from None
        self.status.append(dict(scan=name, status="scanned", **summary(report)))
        write_json(self.output / "scan-status.json", self.status)
        print(f"{name}: scanned", flush=True)
        self.checkpoint(f"{name}: finished")
        return report

    def database_metadata(self):
        metadata = {}
        now = datetime.now(timezone.utc)
        for name in ("db", "java-db"):
            directory = CACHE / name
            info = read_json(directory / "metadata.json")
            info["file_bytes"] = (directory / ("trivy.db" if name == "db" else "trivy-java.db")).stat().st_size
            info["past_next_update"] = now >= datetime.fromisoformat(info["NextUpdate"])
            metadata[name] = info
        metadata["trivy"] = run("trivy", "--version", env=self.env).decode().strip()
        metadata["cache"] = str(CACHE.relative_to(ROOT))
        write_json(self.output / "databases.json", metadata)

    def images(self):
        self.database_metadata()
        locked = read_json(CHART / "files/images.json")
        if len(locked) != 8:
            raise RuntimeError("Expected eight image locks")
        checked = run("python3", HELM / "load-images.py", "--check").decode()
        (self.output / "image-runtime-verification.txt").write_text(checked)
        runtime = {source: (tag, index, platform, cri)
                   for source, tag, index, platform, cri in runtime_image_records(checked)}
        inventory = {}
        failed = []
        for name, lock in locked.items():
            source, manifest = lock["source"], lock["manifest"]
            index = source.split("@")[1]
            tag, target, platform, config = runtime[source]
            if (target, platform) != (index, manifest):
                raise RuntimeError(f"{name}: runtime index or platform manifest differs from the lock")

            def verify(report):
                meta = report["Metadata"]
                if (report["ArtifactName"] != source or source not in meta.get("RepoDigests", [])
                        or meta["ImageID"] not in {index, manifest, config}):
                    raise RuntimeError(f"{name}: scanned Trivy identity differs from the lock")

            try:
                report = self.scan(f"image-{name}", "image",
                                   ["--scanners", "vuln,secret", "--image-config-scanners", "secret",
                                    "--secret-config", "", "--skip-db-update", "--skip-java-db-update",
                                    "--pkg-types", "os,library", "--image-src", "docker",
                                    "--platform", "linux/amd64"], source, verify)
            except RuntimeError:
                failed.append(name)
                continue
            inventory[name] = dict(source=source, runtime_tag=tag, runtime_index=target,
                                   platform_manifest=platform, config=config,
                                   scanner_image_id=report["Metadata"]["ImageID"],
                                   os=report["Metadata"].get("OS"), **summary(report))
            write_json(self.output / "images.json", inventory)
            if inventory[name]["secrets"]:
                raise SystemExit(f"Review redacted image secret findings for {name} before continuing")
        if failed:
            raise RuntimeError("Scan failures for " + ", ".join(failed))

    def observability(self, lock_path, values_path):
        self.database_metadata()
        locks = read_json(lock_path)
        if set(locks) != set(OBSERVABILITY_BINARIES):
            raise RuntimeError("Expected Grafana, Alloy and Loki image locks")
        verified = self.output / "observability-image-identities.log"
        verified.write_bytes(run("python3", HELM / "load-images.py", "--check", "--lock", lock_path))
        inventory = {}
        for source, tag, target, manifest, config in runtime_image_records(verified.read_text()):
            name, = [key for key, entry in locks.items() if entry["source"] == source]
            report = self.scan(f"image-{name}", "image", [
                "--scanners", "vuln,secret", "--image-config-scanners", "secret", "--secret-config", "",
                "--skip-db-update", "--skip-java-db-update", "--pkg-types", "os,library",
                "--image-src", "docker", "--platform", "linux/amd64"], source)
            inventory[name] = dict(source=source, runtime_tag=tag, runtime_target=target,
                                   platform_manifest=manifest, config=config,
                                   report_sha256=sha256(self.output / f"image-{name}.json"))
            if findings(report, "Secrets"):
                raise RuntimeError(f"{name}: review redacted image secret findings")
        write_json(self.output / "observability-images.json", inventory)
        self.observability_config(lock_path, values_path)

    def observability_config(self, lock_path, values_path):
        rendered = self.output / "observability-rendered.yaml"
        chart_hashes = observability_chart_hashes()
        with tempfile.TemporaryDirectory(dir=self.output, prefix="observability-chart-") as work:
            chart = Path(work) / OBSERVABILITY_CHART.name
            shutil.copytree(OBSERVABILITY_CHART, chart)
            shutil.copyfile(lock_path, chart / "files/images.json")
            args = [chart, "--namespace", OBSERVABILITY_CHART.name, "--values", values_path]
            (self.output / "observability-lint.log").write_bytes(run("helm", "lint", "--strict", *args))
            manifest = run("helm", "template", OBSERVABILITY_CHART.name, *args)
            if any(item and item.get("kind") == "Secret" for item in yaml.safe_load_all(manifest)):
                raise RuntimeError("Unexpected Secret in the public observability render")
            rendered.write_bytes(manifest)
        report_name = "config-observability-helm"
        self.scan(report_name, "config", ["--skip-check-update", "--include-non-failures",
                                          "--misconfig-scanners", "kubernetes"], rendered)
        write_json(self.output / "observability-render-evidence.json", dict(
            lock_sha256=sha256(lock_path), chart_sha256=chart_hashes, render_sha256=sha256(rendered),
            values_sha256=sha256(values_path), report_sha256=sha256(self.output / f"{report_name}.json")))

    def metrics(self, lock_path, values_path, prior_images=None):
        if prior_images:
            if self.status or (self.output / "databases.json").exists():
                raise RuntimeError("Reused metrics image evidence needs a dedicated assessment")
            prior = read_json(prior_images / "metrics-assessment.json")
            if prior["scan_flags"] != METRICS_IMAGE_FLAGS:
                raise RuntimeError("Reused metrics image scanner settings differ")
            for name in METRICS_IMAGE_EVIDENCE:
                if sha256(prior_images / name) != prior["checksums"][name]:
                    raise RuntimeError(f"Reused metrics evidence checksum differs for {name}")
                shutil.copyfile(prior_images / name, self.output / name)
            self.status = [row for row in read_json(prior_images / "scan-status.json")
                           if row["scan"] in METRICS_IMAGE_SCANS and row["status"] == "scanned"]
            if sorted(row["scan"] for row in self.status) != sorted(METRICS_IMAGE_SCANS):
                raise RuntimeError("Reused metrics image scans did not succeed")
        else:
            self.metrics_images(lock_path)
        self.metrics_config(lock_path, values_path)

    def metrics_images(self, lock_path):
        from metrics_evidence import EXPECTED

        self.database_metadata()
        locks = read_json(lock_path)
        if set(locks) != set(EXPECTED):
            raise RuntimeError("Unexpected metrics image inventory")
        by_source = {lock["source"]: name for name, lock in locks.items()}
        coverage_path = self.output / "metrics-filesystem-coverage.json"
        run("python3", ROOT / "observability/verify-metrics-coverage.py",
            "--lock", lock_path, "--output", coverage_path)

        verified = self.output / "metrics-image-identities.log"
        verified.write_bytes(run("python3", HELM / "load-images.py", "--check", "--lock", lock_path))
        inventory = {}
        for source, tag, target, manifest, config in runtime_image_records(verified.read_text()):
            name = by_source[source]
            report_name = f"image-{name}"
            report = self.scan(report_name, "image", METRICS_IMAGE_FLAGS, source)
            metadata = report["Metadata"]
            inventory[name] = dict(
                source=source, runtime_tag=tag, runtime_target=target, platform_manifest=manifest,
                config=config, reference=source, repository_digests=metadata["RepoDigests"],
                diff_ids=metadata["DiffIDs"],
                package_counts={item["Target"].lstrip("/"): len(item.get("Packages", []))
                                for item in report["Results"] if item.get("Type") == "gobinary"},
                report_sha256=sha256(self.output / f"{report_name}.json"),
                filesystem_inventory_sha256=sha256(coverage_path),
            )
        if set(inventory) != set(locks):
            raise RuntimeError("Incomplete metrics runtime inventory")
        write_json(self.output / "metrics-images.json", inventory)

    def metrics_config(self, lock_path, values_path):
        rendered = self.output / "metrics-rendered.yaml"
        with tempfile.TemporaryDirectory(dir=self.output, prefix="metrics-chart-") as work:
            chart = Path(work) / METRICS_CHART.name
            shutil.copytree(METRICS_CHART, chart)
            shutil.copyfile(lock_path, chart / "files/images.json")
            args = [chart, "--kube-version", "1.37.0", "--namespace", METRICS_CHART.name, "--values", values_path]
            (self.output / "metrics-lint.log").write_bytes(run("helm", "lint", "--strict", *args))
            manifest = run("helm", "template", METRICS_CHART.name, *args)
            if any(item and item.get("kind") == "Secret" for item in yaml.safe_load_all(manifest)):
                raise RuntimeError("Unexpected rendered Secret")
            rendered.write_bytes(manifest)

        report_name = "config-metrics-helm"
        self.scan(report_name, "config", [
            "--skip-check-update", "--include-non-failures", "--misconfig-scanners", "kubernetes"
        ], rendered)
        write_json(self.output / "metrics-render-evidence.json", dict(
            lock_sha256=sha256(lock_path), chart_sha256=metrics_chart_hashes(),
            values_sha256=sha256(values_path), render_sha256=sha256(rendered),
            report_sha256=sha256(self.output / f"{report_name}.json")))
        evidence_files = (*METRICS_IMAGE_EVIDENCE, "metrics-render-evidence.json",
                          f"{report_name}.json", f"{report_name}.log")
        write_json(self.output / "metrics-assessment.json", dict(
            scan_flags=METRICS_IMAGE_FLAGS, packaging_sha256=sha256(METRICS_PROVENANCE / "minimal-provenance.json"),
            build_sha256=sha256(METRICS_PROVENANCE / "provenance.json"),
            checksums={name: sha256(self.output / name) for name in evidence_files}))

    def java(self):
        self.database_metadata()
        services = ROOT / "services"
        parent = ET.parse(services / "pom.xml")
        modules = [m.text for m in parent.findall("./{*}modules/{*}module")]
        maven_env = {**self.env, "MAVEN_OPTS": "-Xmx512m"}
        version = run("mvn", "-version", env=maven_env)
        if not re.search(rb"Java version: 21(?:\.|,)", version):
            raise RuntimeError("Set JAVA_HOME to a Java 21 installation")
        (self.output / "maven-version.txt").write_bytes(version)
        self.checkpoint("maven effective POM")
        (self.output / "maven-effective-pom.log").write_bytes(run(
            "mvn", "-B", "-o", "-f", services / "pom.xml", "help:effective-pom",
            f"-Doutput={self.output / 'maven-effective-pom.xml'}", env=maven_env))
        flags = ["--scanners", "vuln", "--skip-db-update", "--skip-java-db-update", "--pkg-types", "library"]
        poms = self.scan("java-poms", "fs", [*flags, "--skip-dirs", "**/target"], services)
        pom_targets = {r["Target"]: r.get("Packages", []) for r in poms.get("Results", []) if r.get("Type") == "pom"}
        inventory = {}
        resolved = {}
        for module in modules:
            artifacts = list((services / module / "target").glob("*.jar"))
            if len(artifacts) != 1:
                raise RuntimeError(f"Expected one packaged JAR for {module}")
            jar, = artifacts
            with zipfile.ZipFile(jar) as artifact:
                embedded = sorted(n.removeprefix("BOOT-INF/lib/") for n in artifact.namelist()
                                  if n.startswith("BOOT-INF/lib/") and n.endswith(".jar"))
            with tempfile.TemporaryDirectory(dir=self.output, prefix="java-") as temporary:
                shutil.copyfile(jar, Path(temporary) / jar.name)
                report = self.scan(f"java-{module}", "rootfs", flags, temporary)
            with jar.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            packages = findings(report, "Packages")
            paths = {p.get("FilePath", "").split("/BOOT-INF/lib/", 1)[-1] for p in packages}
            pom_packages = pom_targets.get(f"{module}/pom.xml", [])
            pom_names = {f"{p['Name'].split(':')[-1]}-{p['Version']}.jar" for p in pom_packages}
            classpaths = set()
            for test in (jar.parent / "surefire-reports").glob("TEST-*.xml"):
                properties = {n.get("name"): n.get("value") for n in ET.parse(test).findall("./properties/property")}
                value = properties.get("surefire.test.class.path", "")
                repository = Path(properties.get("localRepository", str(Path.home() / ".m2/repository")))
                for entry in (Path(p) for p in value.split(os.pathsep) if p.endswith(".jar")):
                    classpaths.add(entry.name)
                    if entry.is_relative_to(repository):
                        relative = entry.relative_to(repository)
                        if relative in resolved and resolved[relative] != entry:
                            raise RuntimeError("Maven test reports reference multiple dependency caches")
                        resolved[relative] = entry
            inventory[module] = dict(path=str(jar.relative_to(ROOT)), sha256=digest,
                                     embedded_jars=embedded, unrecognized_embedded_jars=sorted(set(embedded) - paths),
                                     pom_records=len(pom_packages), embedded_outside_pom_scan=sorted(set(embedded) - pom_names),
                                     recorded_test_classpath_jars=sorted(classpaths),
                                     recorded_test_classpath_outside_pom_scan=sorted(classpaths - pom_names),
                                     **summary(report))
        write_json(self.output / "java-artifacts.json", inventory)
        with tempfile.TemporaryDirectory(dir=self.output, prefix="classpath-") as work:
            root = Path(work)
            missing = []
            for path, entry in sorted(resolved.items()):
                if entry.is_file():
                    destination = root / path
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(entry, destination)
                else:
                    missing.append(str(path))
            report = self.scan("java-recorded-test-classpath", "rootfs", flags, root) if resolved else {}
        matched = {p.get("FilePath") for p in findings(report, "Packages") if p.get("Identifier", {}).get("PURL")}
        write_json(self.output / "java-test-classpath-coverage.json",
                   dict(resolved=len(resolved), missing=missing,
                        unrecognized=sorted(str(p) for p in resolved if str(p) not in matched), **summary(report)))

    def source(self):
        tracked, candidate = source_inventory()
        paths = tracked | candidate
        ignored = subprocess.run(["git", "check-ignore", "--no-index", "--stdin", "-z"],
                                 input=b"".join(os.fsencode(p) + b"\0" for p in sorted(paths)),
                                 cwd=ROOT, capture_output=True, check=False, timeout=20)
        if ignored.returncode != 1:
            raise RuntimeError("Tracked paths intersect ignore rules or exclusion verification failed")
        files, links = {}, {}
        for path in sorted(paths):
            local = ROOT / path
            if local.is_symlink():
                target = local.resolve().relative_to(ROOT)
                if target not in tracked or not local.is_file():
                    raise RuntimeError(f"{path}: symlink content is outside the checked source")
                links[str(path)] = str(target)
                continue
            files[path] = (
                path.with_suffix(path.suffix + ".py")
                if str(path) in APPROVED or path.suffix == ".md"
                else path
            )
        if len(set(files.values())) != len(files):
            raise RuntimeError("Source scan path collision")
        flags = ["--scanners", "secret", "--secret-config", "",
                 "--skip-db-update", "--skip-java-db-update"]
        # The intentionally invalid marker exercises Trivy's built-in GitHub PAT rule.
        marker = ("\n# Synthetic Trivy coverage marker " + "ghp_" +
                  "Phase12CoverageFixtureOnly0123456789" + "\n").encode()
        hashes = {}
        binary_assets = {}

        def coverage(mapping, label):
            expected_lines = {}
            with tempfile.TemporaryDirectory(dir=self.output, prefix="source-") as work:
                original, control = Path(work) / "original", Path(work) / "control"
                for path, alias in mapping.items():
                    raw = (ROOT / path).read_bytes()
                    digest = hashlib.sha256(raw).hexdigest()
                    if hashes.setdefault(str(path), digest) != digest:
                        raise RuntimeError("Source changed between the original and fallback scans")
                    record = binary_record(path, raw)
                    if record is not None:
                        binary_assets[str(path)] = record
                    raw = source_bytes(path, raw)
                    expected_lines[alias] = raw.count(b"\n") + 2
                    for folder, content in ((original, raw), (control, raw + marker)):
                        target = folder / alias
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(content)
                tested = self.scan(f"source-control{label}", "fs", flags, control)
                actual = self.scan(f"source-original{label}", "fs", flags, original)
            detected = {Path(r["Target"]) for r in tested.get("Results", [])
                        if any(s["RuleID"] == "github-pat" and s["StartLine"] == expected_lines.get(Path(r["Target"]))
                               for s in r.get("Secrets", []))}
            return detected, actual

        detected, actual = coverage(files, "")
        missed = [path for path, alias in files.items() if alias not in detected]
        # Trivy's built-in path allow rules can skip test folders and example filenames.
        missing = {path: Path(f"source-{number:03}.py") for number, path in enumerate(missed, 1)}
        recovered, fallback = coverage(missing, "-fallback") if missing else (set(), {})
        gaps = sorted(str(p) for p, a in missing.items() if a not in recovered)
        results = {**files, **missing}
        write_json(self.output / "source-coverage.json",
                   dict(tracked=len(tracked), candidate=len(candidate - tracked), intended=len(paths),
                        unique_files_exported=len(files), symlink_aliases=links,
                        markdown=sum(p.suffix == ".md" for p in files), fallback_files=sorted(map(str, missing)),
                        coverage_gaps=gaps, covered=len(files) - len(gaps),
                        secret_findings=len(findings(actual, "Secrets")) + len(findings(fallback, "Secrets")),
                        scan_paths={str(p): str(a) for p, a in results.items()},
                         binary_assets=binary_assets, sha256=hashes))
        if gaps:
            raise RuntimeError("Source coverage incomplete; see source-coverage.json")
        if findings(actual, "Secrets") or findings(fallback, "Secrets"):
            raise SystemExit("Review redacted source secret findings before continuing")

    def business_config(self, lock_path, enable_metrics, candidate=True):
        profile_definitions = yaml.safe_load((CHART / "files/topology.yaml").read_text())["profiles"]
        rendered = self.output / "rendered"
        rendered.mkdir()
        with tempfile.TemporaryDirectory(dir=self.output, prefix="business-chart-") as work:
            chart = Path(work) / CHART.name
            shutil.copytree(CHART, chart)
            shutil.copyfile(lock_path, chart / "files/images.json")
            for profile in profile_definitions:
                release = f"connectbridge-{profile}"
                args = [str(chart), "--kube-version", "1.37.0", "-n", release, "--set", f"profile={profile}"]
                if enable_metrics and profile in {"app", "messaging", "gateway"}:
                    args += ["--set", "metrics.enabled=true"]
                (self.output / f"helm-lint-{profile}.log").write_bytes(
                    run("helm", "lint", "--strict", *args, stderr=subprocess.STDOUT))
                with (self.output / f"helm-template-{profile}.log").open("wb") as log:
                    data = run("helm", "template", release, *args, stderr=log)
                if any(o.get("kind") == "Secret" for o in yaml.safe_load_all(data) if o):
                    raise RuntimeError("Unexpected Secret in public Helm render")
                (rendered / f"{profile}.yaml").write_bytes(data)
        self.scan("config-helm-rendered", "config",
                  ["--skip-check-update", "--include-non-failures", "--misconfig-scanners", "kubernetes"], rendered)
        association = "candidate-render-evidence.json" if candidate else "business-render-evidence.json"
        write_json(self.output / association, dict(
            lock_sha256=sha256(lock_path), chart_sha256=business_chart_hashes(),
            report_sha256=sha256(self.output / "config-helm-rendered.json"),
            renders={file.name: sha256(file) for file in rendered.glob("*.yaml")}))

    def dockerfiles(self):
        tracked, candidate = source_inventory()
        with tempfile.TemporaryDirectory(dir=self.output, prefix="dockerfiles-") as work:
            target = Path(work)
            for path in sorted(tracked | candidate):
                if path.match("*Dockerfile"):
                    dest = target / path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / path, dest)
            self.scan("config-dockerfiles", "config",
                      ["--skip-check-update", "--include-non-failures", "--misconfig-scanners", "dockerfile",
                       "--file-patterns", "dockerfile:.*Dockerfile$"], target)

    def infra_config(self, compose_baseline):
        tracked, candidate_files = source_inventory()
        paths = sorted(tracked | candidate_files)
        baseline_args = ["--compose-baseline", compose_baseline] if compose_baseline else []
        with (self.output / "helm-config-verifier.log").open("wb") as log:
            subprocess.run(["python3", HELM / "verify-config.py", *baseline_args],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=45)
        checks = ["--skip-check-update", "--include-non-failures"]
        self.scan("config-kind-source", "config", [*checks, "--misconfig-scanners", "kubernetes"],
                  ROOT / "infrastructure/kind")
        self.dockerfiles()
        with tempfile.TemporaryDirectory(dir=self.output, prefix="config-") as work:
            work = Path(work)
            for name, pattern, scanner in (("terraform", "infrastructure/terraform/*.tf", "terraform"),
                                           ("compose", "deployment/docker/compose*.yaml", None)):
                target = work / name
                for path in paths:
                    if path.match(pattern):
                        dest = target / path
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT / path, dest)
                self.scan(f"config-{name}", "config",
                          [*checks, "--misconfig-scanners", scanner] if scanner else checks, target)
                if name == "compose":
                    self.compose(target / "deployment/docker")
        ansible = ROOT / "infrastructure/ansible"
        settings = ConfigParser()
        settings.read(ansible / "ansible.cfg")
        ansible_checks = {"host_key_checking": settings.getboolean("defaults", "host_key_checking"),
                          "become_default": settings.getboolean("privilege_escalation", "become"),
                          "playbooks": {}}
        defaults = yaml.safe_load((ansible / "roles/project_configuration/defaults/main.yml").read_text())
        for mode in ("project_directory_mode", "project_configuration_mode"):
            ansible_checks[mode] = defaults[mode]
        for name in ("site", "configure", "preflight"):
            playbook = f"playbooks/{name}.yml"
            environment = {**self.env, "ANSIBLE_LOCAL_TEMP": str(self.output / "ansible-tmp")}
            (self.output / f"ansible-syntax-{name}.log").write_bytes(
                run("ansible-playbook", "--syntax-check", playbook, cwd=ansible, env=environment))
            ansible_checks["playbooks"][name] = [{field: play[field] for field in ("hosts", "become")}
                                                 for play in yaml.safe_load((ansible / playbook).read_text())]
            self.scan(f"config-ansible-{name}", "config",
                      [*checks, "--misconfig-scanners", "ansible", "--ansible-playbook", str(ansible / playbook),
                       "--ansible-inventory", str(ansible / "inventories/local/hosts.yml")], ansible)
        write_json(self.output / "ansible-native-checks.json", ansible_checks)
        # Terraform's provider sockets can exceed the Unix path limit in a nested evidence directory.
        with tempfile.TemporaryDirectory(dir=ROOT / "logs", prefix="tf-") as provider_temp:
            terraform = subprocess.run(
                ["terraform", f"-chdir={ROOT / 'infrastructure/terraform'}", "validate", "-json"],
                env={**self.env, "TMPDIR": provider_temp}, capture_output=True, timeout=60, check=False)
        (self.output / "terraform-validate.json").write_bytes(terraform.stdout)
        (self.output / "terraform-validate.log").write_bytes(terraform.stderr)
        terraform.check_returncode()

    def compose(self, directory):
        base = directory / "compose.yaml"
        broker = directory / "compose.phase8.yaml"
        apps = directory / "compose.phase9-apps.yaml"
        profiles = {"base": (base,), "messaging": (base, broker),
                    "identity": (directory / "compose.phase9.yaml",), "apps": (base, broker, apps),
                    "gateway": (base, broker, apps, directory / "compose.phase10.yaml")}
        required = {key for file in directory.glob("compose*.yaml")
                    for key in re.findall(r"\$\{([A-Z][A-Z0-9_]*):\?", file.read_text())}
        synthetic = directory / ".env.phase9-apps"
        synthetic.write_text("".join(f"{key}=phase12-synthetic\n" for key in sorted(required)))
        # Supply only synthetic overrides, with no ambient Compose or application credentials.
        env = {key: self.env[key] for key in ("PATH", "HOME", "TMPDIR")}
        promoted = ROOT / "deployment/docker/phase12-images.env"
        checks = {}
        for name, files in profiles.items():
            args = [arg for path in files for arg in ("-f", str(path))]
            image_env = ["--env-file", promoted] if promoted.exists() and name in ("identity", "apps", "gateway") else []
            model = json.loads(run("docker", "compose", "-p", "connectbridge-phase12-audit",
                                   "--env-file", synthetic, *image_env, *args, "config", "--format", "json", env=env))
            checks[name] = {service: dict(
                image=spec.get("image"),
                ports=[{k: p.get(k) for k in ("host_ip", "published", "target")} for p in spec.get("ports", [])],
                privileged=spec.get("privileged", False), network_mode=spec.get("network_mode"),
                pid_mode=spec.get("pid"), ipc_mode=spec.get("ipc"),
                docker_socket=any("docker.sock" in str(v.get("source", "")) for v in spec.get("volumes", [])),
                user=spec.get("user"), read_only=spec.get("read_only", False),
                security_opt=spec.get("security_opt", []), cap_drop=spec.get("cap_drop", []),
                memory_limit=spec.get("mem_limit"), cpus=spec.get("cpus"))
                            for service, spec in model["services"].items()}
        write_json(self.output / "compose-native-checks.json", checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", nargs="*", choices=(*SCOPES, "business-config", "infra-config", "dockerfiles", "observability-config", "all"))
    parser.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    parser.add_argument("--assignment", choices=("a", "b", "c"), default="a")
    parser.add_argument("--observability-lock", type=Path, default=OBSERVABILITY_CHART / "files/images.json")
    parser.add_argument("--observability-values", type=Path, default=ROOT / "data/phase13-kind/api-values.json")
    parser.add_argument("--compose-baseline", type=Path, help="image lock used by the isolated Compose baseline")
    parser.add_argument("--business-lock", type=Path, help="assess a staged business image lock")
    parser.add_argument("--business-metrics", action="store_true", help="render the private metrics settings")
    parser.add_argument("--evidence-root", type=Path, help="optional project-local output root")
    parser.add_argument("--metrics-lock", type=Path, default=METRICS_CHART / "files/images.json")
    parser.add_argument("--metrics-values", type=Path)
    parser.add_argument("--reuse-metrics-images", type=Path, help="reuse a fresh, checksummed immutable image assessment")
    args = parser.parse_args()
    scopes = SCOPES if not args.scope or "all" in args.scope else args.scope
    if "metrics" in scopes and not args.metrics_values:
        parser.error("metrics requires --metrics-values")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.run_id):
        parser.error("run-id must be a simple directory name")
    os.umask(0o077)
    evidence_root = args.evidence_root.resolve() if args.evidence_root else EVIDENCE.with_name(f"assignment-{args.assignment}")
    if not evidence_root.is_relative_to(ROOT / "logs"):
        parser.error("evidence root must be within the project logs directory")
    output = evidence_root / args.run_id
    output.mkdir(parents=True)
    print(f"Evidence directory {output.relative_to(ROOT)}", flush=True)
    assessment = Assessment(output)
    for scope in scopes:
        if scope == "observability":
            assessment.observability(args.observability_lock.resolve(), args.observability_values.resolve())
        elif scope == "metrics":
            assessment.metrics(
                args.metrics_lock.resolve(),
                args.metrics_values.resolve(), args.reuse_metrics_images
            )
        elif scope in {"business-config", "config"}:
            lock = args.business_lock or CHART / "files/images.json"
            assessment.business_config(lock.resolve(), args.business_metrics, bool(args.business_lock))
            if scope == "config":
                assessment.infra_config(args.compose_baseline)
        elif scope == "infra-config":
            assessment.infra_config(args.compose_baseline)
        elif scope == "observability-config":
            assessment.observability_config(args.observability_lock.resolve(), args.observability_values.resolve())
        else:
            getattr(assessment, scope)()
    assessment.checkpoint("finish")


if __name__ == "__main__":
    main()
