#!/usr/bin/env python3
"""Evaluate ConnectBridge release evidence against the reviewable security policy."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

import yaml

from assess import (CHART, METRICS_CHART, METRICS_IMAGE_EVIDENCE, METRICS_IMAGE_FLAGS, METRICS_PROVENANCE, OBSERVABILITY_BINARIES,
                    OBSERVABILITY_CHART, ROOT, SEVERITIES, business_chart_hashes, metrics_chart_hashes, observability_chart_hashes,
                    read_json, sha256, source_inventory, summary)
from metrics_evidence import EXPECTED as METRICS_BINARIES, validate_component

HERE = Path(__file__).resolve().parent
APP_MODULES = ("crm", "inventory", "billing", "middleware")
MODULES = (*APP_MODULES, "http-support", "messaging-support")
CONFIG = ("helm-rendered", "kind-source", "dockerfiles", "terraform", "compose",
          "ansible-site", "ansible-configure", "ansible-preflight", "observability-helm", "metrics-helm")
HELM_PROFILES = ("identity", "app", "gateway", "data", "messaging")
OBSERVABILITY_IMAGE_SCOPES = {f"image-{component}" for component in OBSERVABILITY_BINARIES}
METRICS_IMAGE_SCOPES = {f"image-{component}" for component in METRICS_BINARIES}
METRICS_REPORTS = METRICS_IMAGE_SCOPES | {"config-metrics-helm"}
METRICS_WORKLOADS = {"prometheus": "prometheus", "postgresql-exporter": "postgres-exporter",
                     "identity-db-exporter": "postgres-exporter"}

SAFE = re.compile(r"[A-Za-z0-9_.:/@+-]{1,260}")
DIGEST = re.compile(r"(?:sha256:)?[0-9a-f]{64}")


class InvalidEvidence(ValueError):
    pass


def require(condition, label):
    if not condition:
        raise InvalidEvidence(label)


def unique(items, label):
    require(len(items) == len(set(items)), label)
    return set(items)


def plain(value):
    return isinstance(value, str) and bool(SAFE.fullmatch(value))


def iso(value):
    timestamp = datetime.fromisoformat(value)
    require(timestamp.tzinfo is not None, "database timestamp must include a timezone")
    return timestamp


def db_valid(metadata, policy, now):
    for name, version in (("db", 2), ("java-db", 1)):
        item = metadata[name]
        updated, downloaded, next_update = (iso(item[k]) for k in ("UpdatedAt", "DownloadedAt", "NextUpdate"))
        require(item["Version"] == version and item["file_bytes"] > 0,
                f"{name} metadata schema or size is invalid")
        require(updated <= downloaded <= now + timedelta(minutes=5) and next_update > updated,
                f"{name} timestamps are inconsistent")
        require(now - updated <= timedelta(hours=policy["database_max_age_hours"][name]),
                f"{name} vulnerability intelligence is stale")


def exceptions(policy, now, inventory):
    require(policy["schema"] == 1, "policy schema is unsupported")
    ttl = policy["maximum_exception_days"]
    require(type(ttl) is int and 1 <= ttl <= 90, "exception lifetime must be between one and 90 days")
    limits = policy["database_max_age_hours"]
    require(set(limits) == {"db", "java-db"} and
            all(type(limits[k]) is int and 0 < limits[k] <= n for k, n in (("db", 48), ("java-db", 96))),
            "database freshness limits are invalid")
    approved = []
    for entry in policy["approved_exceptions"]:
        kind = entry["kind"]
        identity = entry["match"]
        scope = identity["scope"]
        require(scope not in METRICS_REPORTS, "metrics findings do not permit policy exceptions")
        exact = {"scope", "id", "package", "installed_version", "image_digest"} if kind == "vulnerability" else {
            "scope", "id", "resource", "fingerprint"}
        if kind == "vulnerability" and scope in OBSERVABILITY_IMAGE_SCOPES:
            exact.add("target")
        require(kind in ("vulnerability", "misconfiguration") and set(identity) == exact
                and all(plain(v) for v in identity.values()), "exception selector must be exact")
        if kind == "vulnerability":
            require(scope in inventory and identity["image_digest"] == inventory[scope].split("@")[1],
                    "vulnerability exception does not match the locked image digest")
        else:
            require(scope in {f"config-{s}" for s in CONFIG} and DIGEST.fullmatch(identity["fingerprint"]),
                    "infrastructure exception requires a specific report and finding fingerprint")
        approval = entry["approval"]
        require(approval["status"] == "approved" and all(
            isinstance(approval[key], str) and approval[key].strip() for key in ("by", "reference")),
            "exception approval is missing")
        for key in ("reason", "evidence", "compensating_controls", "remediation_status"):
            require(isinstance(entry[key], str) and entry[key].strip(), "exception justification is incomplete")
        expires = iso(entry["expires_at"])
        accepted = iso(approval["at"])
        require(accepted <= now < expires <= accepted + timedelta(days=ttl),
                "exception expired or its approval window is invalid")
        if kind == "vulnerability" and scope in OBSERVABILITY_IMAGE_SCOPES:
            review = iso(entry["review_at"])
            require(accepted <= review < expires, "observability exception review is outside the approval window")
            require(now < review, "observability exception review is overdue")
        require((kind, identity) not in approved, "duplicate exception")
        approved.append((kind, identity))
    return approved


def validate_report(report, name):
    image = name.startswith("image-")
    require(report["SchemaVersion"] == 2 and report["ArtifactType"] == (
        "container_image" if image else "filesystem"), f"{name} has an invalid Trivy schema")
    require(isinstance(report["ArtifactName"], str) and report["ArtifactName"], f"{name} artifact is missing")
    require(isinstance(report.get("Results", []), list), f"{name} results must be a list")
    for result in report.get("Results", []):
        require(isinstance(result["Target"], str) and result["Target"], f"{name} target is missing")
        require(isinstance(result.get("Packages", []), list), f"{name} package inventory must be a list")
        for field, fields in (("Vulnerabilities", ("VulnerabilityID", "PkgName", "InstalledVersion")),
                              ("Misconfigurations", ("ID", "Status")), ("Secrets", ("RuleID",))):
            rows = result.get(field, [])
            require(isinstance(rows, list), f"{name} {field} must be a list")
            for row in rows:
                require(all(isinstance(row[k], str) and row[k] for k in fields) and row["Severity"] in SEVERITIES,
                        f"{name} contains a malformed {field} record")
                if field == "Misconfigurations":
                    require(row["Status"] in ("PASS", "FAIL", "EXCEPTION"), f"{name} has an invalid check status")
                    require(row["Status"] != "EXCEPTION", f"{name} contains a scanner-suppressed check")
    return report


def targets(report, kind):
    return {r["Target"] for r in report.get("Results", []) if r.get("Type") == kind}


def source_check(coverage, reports, paths):
    from source_binary import source_bytes, binary_record
    binary_assets = {}
    normal = {str(p) for p in paths if not (ROOT / p).is_symlink()}
    aliases = {str(p): str((ROOT / p).resolve().relative_to(ROOT))
               for p in paths if (ROOT / p).is_symlink()}
    scanned = coverage["scan_paths"]
    require(set(scanned) == normal and coverage["symlink_aliases"] == aliases
            and set(aliases.values()) <= normal and coverage["covered"] == len(normal)
            and coverage["intended"] == len(paths) and not coverage["coverage_gaps"],
            "source inventory or coverage is incomplete")
    require(len(set(scanned.values())) == len(normal) and set(coverage["sha256"]) == normal,
            "source checksum or scan-path inventory is incomplete")
    fallback = unique(coverage["fallback_files"], "duplicate source fallback path")
    require(fallback <= normal, "unexpected source fallback path")
    for path in normal:
        raw = (ROOT / path).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == coverage["sha256"][path], "source bytes changed after scanning")
        try:
            record = binary_record(path, raw)
            if record is not None:
                binary_assets[path] = record
            raw = source_bytes(path, raw)
        except ValueError as exc:
            require(False, str(exc))
        name = "source-control-fallback" if path in fallback else "source-control"
        require((scanned[path], raw.count(b"\n") + 2) in reports[name], "source positive-control evidence is incomplete")
    require(coverage.get("binary_assets", {}) == binary_assets,
            "binary validation evidence is incomplete or changed")


def misconfig_fingerprint(row):
    text = row.get("Message", "")
    require(isinstance(text, str) and bool(text), "misconfiguration finding lacks resource evidence")
    return hashlib.sha256(text.encode()).hexdigest()


def candidate_image(directory, report_path, name, lock, released, image_id):
    provenance = read_json(directory / f"provenance-{name}.json")
    image = lock["source"]
    require(provenance["digest_reference"] == image
            and provenance["manifest"] == lock["manifest"] == image.split("@")[1]
            and provenance["base_source"] == released["source"]
            and provenance["base_platform_manifest"] == released["manifest"]
            and DIGEST.fullmatch(provenance["config"])
            and image_id in {provenance["manifest"], provenance["config"]},
            f"image-{name} candidate provenance or identity differs from its lock")
    require(provenance["report"] == report_path.name and provenance["report_sha256"] == sha256(report_path),
            f"image-{name} candidate report checksum differs from its provenance")


def candidate_render(directory, report_path, lock_path):
    association = read_json(directory / "candidate-render-evidence.json")
    require(association["lock_sha256"] == sha256(lock_path)
            and association["report_sha256"] == sha256(report_path),
            "candidate Helm report is not associated with the selected lock")
    for profile in HELM_PROFILES:
        render = f"{profile}.yaml"
        require(association["renders"][render] == sha256(directory / "rendered" / render),
                "candidate Helm render checksum differs from the scanned inputs")


def released_business_render(directory, report_path, locks):
    require(not (directory / "candidate-render-evidence.json").exists(),
            "candidate Helm evidence cannot substitute for the released render")
    association = read_json(directory / "business-render-evidence.json")
    rendered = {profile: directory / "rendered" / f"{profile}.yaml" for profile in HELM_PROFILES}
    require(association == dict(lock_sha256=sha256(CHART / "files/images.json"),
                                chart_sha256=business_chart_hashes(), report_sha256=sha256(report_path),
                                renders={path.name: sha256(path) for path in rendered.values()}),
            "released business Helm evidence checksum or chart inputs differ")
    profiles = yaml.safe_load((CHART / "files/topology.yaml").read_text())["profiles"]
    for profile, path in rendered.items():
        objects = [item for item in yaml.safe_load_all(path.read_text()) if item]
        deployments = [item for item in objects if item["kind"] == "Deployment"]
        require(all(item["kind"] != "Secret" for item in objects)
                and len(deployments) == len(profiles[profile])
                and {item["metadata"]["name"] for item in deployments} == set(profiles[profile]),
                f"released {profile} workload inventory differs")
        for item in deployments:
            name = item["metadata"]["name"]
            lock = locks["postgresql" if name == "identity-db" else name]
            tag = f"docker.io/connectbridge-local/{'postgresql' if name == 'identity-db' else name}:lock-"
            tag += lock["source"].split("@sha256:", 1)[1]
            spec = item["spec"]["template"]["spec"]
            container, = spec["containers"]
            require(item["metadata"]["namespace"] == f"connectbridge-{profile}" and container["name"] == name
                    and all(row["image"] == tag and row["imagePullPolicy"] == "Never"
                            for row in [container, *spec.get("initContainers", [])]),
                    f"released {name} workload image differs from the assessed lock")


def observability_image(directory, report_path, name, lock, report):
    recorded = read_json(directory / "observability-images.json")[name]
    source = lock["source"]
    index = source.split("@")[1]
    manifest = lock["manifest"]
    require(recorded["source"] == source and recorded["platform_manifest"] == manifest
            and recorded["runtime_tag"] == f"docker.io/connectbridge-local/{name}:lock-{index[7:]}"
            and recorded["runtime_target"] in {index, manifest} and DIGEST.fullmatch(recorded["config"])
            and report["Metadata"]["ImageID"] in {index, manifest, recorded["config"]}
            and recorded["report_sha256"] == sha256(report_path),
            f"image-{name} scan or runtime identity differs from the observability lock")
    require(any(r.get("Type") == "gobinary" and r["Target"] == OBSERVABILITY_BINARIES[name]
                and r.get("Packages") for r in report["Results"]), f"image-{name} embedded Go coverage missing")


def observability_render(directory, report_path, lock_path, values_path, locks):
    rendered = directory / "observability-rendered.yaml"
    association = read_json(directory / "observability-render-evidence.json")
    require(association == dict(lock_sha256=sha256(lock_path), chart_sha256=observability_chart_hashes(),
                                values_sha256=sha256(values_path), render_sha256=sha256(rendered),
                                report_sha256=sha256(report_path)),
            "observability Helm evidence checksum or chart inputs differ")
    resources = [item for item in yaml.safe_load_all(rendered.read_text()) if item]
    require(resources and all(item["kind"] != "Secret" for item in resources),
            "observability Helm manifest is empty or contains a Secret")
    deployments = [item for item in resources if item["kind"] == "Deployment"]
    require(len(deployments) == len(locks) and {item["metadata"]["name"] for item in deployments} == set(locks),
            "observability Helm Deployment coverage differs from the image lock")
    for deployment in deployments:
        name = deployment["metadata"]["name"]
        spec = deployment["spec"]
        containers = spec["template"]["spec"]["containers"]
        index = locks[name]["source"].split("@sha256:")[1]
        require(deployment["metadata"]["namespace"] == OBSERVABILITY_CHART.name and spec["replicas"] == 1
                and len(containers) == 1 and containers[0]["name"] == name
                and containers[0]["image"] == f"docker.io/connectbridge-local/{name}:lock-{index}"
                and containers[0]["imagePullPolicy"] == "Never",
                f"{name} rendered Deployment differs from the reviewed observability lock")


def prometheus_alert_config(config, deployment, values_path):
    data = config["data"]
    config_path = "/etc/connectbridge/prometheus.yml"
    rule_path = "/etc/connectbridge/alerts.yaml"
    require(config["metadata"]["namespace"] == METRICS_CHART.name
            and set(data) == {"prometheus.yml", "alerts.yaml"},
            "metrics Helm render lacks the expected Prometheus alert ConfigMap")
    rules = (METRICS_CHART / "files/alerts.yaml").read_text().rstrip("\n")
    require(data["alerts.yaml"] == rules, "rendered alert rules differ from the reviewed chart rules")
    values = yaml.safe_load(values_path.read_text())
    prometheus_config = yaml.safe_load(data["prometheus.yml"])
    require(values["alerting"]["enabled"] is True and prometheus_config["rule_files"] == [rule_path]
            and not any(prometheus_config.get(key) for key in ("alerting", "remote_write", "remote_read")),
            "Prometheus must load only the reviewed local alert rule file")
    pod = deployment["spec"]["template"]
    expected_hash = hashlib.sha256((data["prometheus.yml"] + "\n" + data["alerts.yaml"]).encode()).hexdigest()
    require(pod["metadata"]["annotations"]["checksum/config"] == expected_hash,
            "Prometheus rollout checksum does not cover the loaded configuration and rules")
    spec = pod["spec"]
    volumes = [entry for entry in spec["volumes"] if entry["name"] == "config"]
    require(volumes == [dict(name="config", configMap=dict(name=config["metadata"]["name"]))],
            "Prometheus configuration volume differs from the assessed ConfigMap")
    container, = spec["containers"]
    mounts = [mount for mount in container["volumeMounts"]
              if mount["name"] == "config" or mount["mountPath"].startswith("/etc/connectbridge")]
    require(mounts == [dict(name="config", mountPath="/etc/connectbridge", readOnly=True)],
            "Prometheus rules must be loaded from the read-only configuration mount")
    args = [f"--config.file={config_path}", "--storage.tsdb.path=/prometheus",
            f"--storage.tsdb.retention.time={values['retentionTime']}",
            f"--storage.tsdb.retention.size={values['retentionSize']}", "--web.listen-address=0.0.0.0:9090"]
    require(sorted(container["args"]) == sorted(args), "Prometheus flags differ from the reviewed runtime settings")


def metrics_evidence(entries, locks, lock_path, values_path):
    require(all(name in entries for name in METRICS_REPORTS), "metrics assessment reports are missing")
    directory = entries["config-metrics-helm"][0]
    require(all(entries[name][0] == directory for name in METRICS_REPORTS),
            "metrics assessment reports must come from one run")
    packaging_path = METRICS_PROVENANCE / "minimal-provenance.json"
    build_path = METRICS_PROVENANCE / "provenance.json"
    assessment = read_json(directory / "metrics-assessment.json")
    evidence_files = (*METRICS_IMAGE_EVIDENCE, "metrics-render-evidence.json",
                      "config-metrics-helm.json", "config-metrics-helm.log")
    require(assessment["scan_flags"] == METRICS_IMAGE_FLAGS
            and assessment["packaging_sha256"] == sha256(packaging_path)
            and assessment["build_sha256"] == sha256(build_path)
            and assessment["checksums"] == {name: sha256(directory / name) for name in evidence_files},
            "metrics assessment checksum, provenance or scanner configuration mismatch")

    packaging = read_json(packaging_path)
    build = read_json(build_path)["images"]
    filesystem_path = directory / "metrics-filesystem-coverage.json"
    filesystem = read_json(filesystem_path)
    identities = read_json(directory / "metrics-images.json")
    require(set(packaging) == set(build) == set(filesystem) == set(identities) == set(locks),
            "metrics assessment inventory is incomplete")
    for name, lock in locks.items():
        source, manifest = lock["source"], lock["manifest"]
        repository = source.split("@")[1]
        packaged, original, identity = packaging[name], build[name], identities[name]
        report_path = directory / f"image-{name}.json"
        require(identity["source"] == identity["reference"] == source and identity["platform_manifest"] == manifest
                and identity["runtime_tag"] == f"docker.io/connectbridge-local/{name}:lock-{repository[7:]}"
                and identity["runtime_target"] in {manifest, repository}
                and identity["report_sha256"] == sha256(report_path)
                and identity["filesystem_inventory_sha256"] == sha256(filesystem_path)
                and packaged["repository_digest"] == repository
                and packaged["platform_descriptor"]["platform"] == {"os": "linux", "architecture": "amd64"},
                f"{name} runtime or report identity differs from its metrics lock")
        require(packaged["previous_candidate"] == dict(source=original["source"],
                                                       manifest=original["platform_manifest"])
                and packaged["dockerfile_sha256"] == sha256(ROOT / packaged["dockerfile"]).split(":")[1]
                and original["dockerfile_sha256"] == "sha256:" + hashlib.sha256(original["original_dockerfile"].encode()).hexdigest()
                and original["current_dockerfile_sha256"] == sha256(ROOT / original["dockerfile"])
                and original["dependency_patch_sha256"] == sha256(ROOT / original["dependency_patch"])
                and {path: filesystem[name]["files"][path]["sha256"] for path in METRICS_BINARIES[name]}
                == {"bin/" + binary: checksum for binary, checksum in original["binaries"].items()},
                f"{name} packaging, dependency patch or original binary checksum differs")
        try:
            coverage = validate_component(name, lock, packaged, read_json(report_path), filesystem[name], identity,
                                          enforce_findings=False)
            require(coverage["package_counts"] == packaged["package_counts"],
                    f"{name} Go package inventory differs from the reviewed baseline")
        except ValueError as error:
            raise InvalidEvidence(f"{name} {error}") from None

    render = directory / "metrics-rendered.yaml"
    association = read_json(directory / "metrics-render-evidence.json")
    require(association == dict(lock_sha256=sha256(lock_path), chart_sha256=metrics_chart_hashes(),
                                values_sha256=sha256(values_path), render_sha256=sha256(render),
                                report_sha256=sha256(directory / "config-metrics-helm.json")),
            "metrics Helm evidence checksum or chart inputs differ")
    resources = [item for item in yaml.safe_load_all(render.read_text()) if item]
    require(all(item["kind"] in {"ConfigMap", "Deployment", "NetworkPolicy", "PersistentVolumeClaim", "Service"}
                for item in resources), "unexpected resource in metrics Helm render")
    deployments = [item for item in resources if item["kind"] == "Deployment"]
    require(len(deployments) == len(METRICS_WORKLOADS)
            and {item["metadata"]["name"] for item in deployments} == set(METRICS_WORKLOADS),
            "metrics Helm Deployment coverage differs from the full metrics inventory")
    for deployment in deployments:
        name = deployment["metadata"]["name"]
        component = METRICS_WORKLOADS[name]
        spec = deployment["spec"]
        containers = spec["template"]["spec"]["containers"]
        require(deployment["metadata"]["namespace"] == METRICS_CHART.name and spec["replicas"] == 1
                and not spec["template"]["spec"].get("initContainers") and len(containers) == 1
                and containers[0]["name"] == component and containers[0]["image"] == identities[component]["runtime_tag"]
                and containers[0]["imagePullPolicy"] == "Never",
                f"{name} rendered Deployment differs from the reviewed metrics lock")
    config, = [item for item in resources if item["kind"] == "ConfigMap"
               and item["metadata"]["name"] == "prometheus-config"]
    prometheus, = [item for item in deployments if item["metadata"]["name"] == "prometheus"]
    prometheus_alert_config(config, prometheus, values_path)
    scrape = yaml.safe_load(config["data"]["prometheus.yml"])["scrape_configs"]
    target_inventory = yaml.safe_load((METRICS_CHART / "files/targets.yaml").read_text())
    jobs = {"prometheus", *(entry["name"] for group in target_inventory.values() for entry in group)}
    require(len(scrape) == len(jobs) and {entry["job_name"] for entry in scrape} == jobs,
            "metrics Helm render does not cover the complete scrape inventory")


def gate_exit(result):
    return 2 if result["evidence_errors"] else (1 if result["blocked"] else 0)


def observability_controls(evidence_path, entries, approvals, now):
    require(evidence_path is not None, "approved observability dispositions require live control evidence")
    controls = read_json(evidence_path)
    verified = iso(controls["verified_at"])
    require(max(iso(entry["approval"]["at"]) for entry in approvals) <= verified <= now,
            "observability controls must be verified after owner approval")
    alloy_directory = entries["image-alloy"][0]
    alloy = read_json(alloy_directory / "observability-images.json")["alloy"]
    render_directory = entries["config-observability-helm"][0]
    deployed = read_json(OBSERVABILITY_CHART / "files/images.json")
    aliases = {name: f"docker.io/connectbridge-local/{name}:lock-" + deployed[name]["source"].split("@sha256:")[1]
               for name in ("alloy", "grafana")}
    require(controls["status"] == "verified" and controls["network_policies"] == 5
            and controls["report_sha256"] == sha256(alloy_directory / "image-alloy.json")
            and controls["render_sha256"] == sha256(render_directory / "observability-rendered.yaml")
            and controls["config_sha256"] == sha256(OBSERVABILITY_CHART / "files/config.alloy").split(":")[1]
            and controls["cri_config"] == alloy["config"] and DIGEST.fullmatch(controls["alloy_binary_sha256"])
            and controls["alloy_runtime_image"] == aliases["alloy"]
            and controls["grafana_runtime_image"] == aliases["grafana"],
            "observability control evidence differs from the assessed release or live image")


def evaluate(name, report, approved, result, image=None):
    for target in report.get("Results", []):
        for v in target.get("Vulnerabilities", []):
            sev = v["Severity"]
            result["vulnerabilities"][sev] += 1
            if v.get("FixedVersion"):
                result["fix_listed"] += 1
                if all(plain(v[key]) for key in ("VulnerabilityID", "PkgName", "InstalledVersion")):
                    result.setdefault("fix_decisions", []).append(dict(
                        scope=name, id=v["VulnerabilityID"], package=v["PkgName"], severity=sev,
                        installed_version=v["InstalledVersion"],
                        listed_versions=[s.strip() for s in v["FixedVersion"].split(",") if plain(s.strip())],
                        action="review-listing-and-vendor-patch"))
            selector = dict(scope=name, id=v["VulnerabilityID"], package=v["PkgName"],
                            installed_version=v["InstalledVersion"], image_digest=image)
            if name in OBSERVABILITY_IMAGE_SCOPES:
                selector["target"] = target["Target"]
            unresolved_metrics = name in METRICS_IMAGE_SCOPES and sev in {"HIGH", "UNKNOWN"}
            if unresolved_metrics or sev == "CRITICAL" or (sev == "HIGH" and ("vulnerability", selector) not in approved):
                code = v["VulnerabilityID"] if plain(v["VulnerabilityID"]) else "unrecognized-advisory-id"
                result["blocked"].append(f"{name} {sev} vulnerability {code}")
        for m in target.get("Misconfigurations", []):
            if m["Status"] != "FAIL":
                continue
            sev = m["Severity"]
            result["misconfigurations"][sev] += 1
            if sev in ("CRITICAL", "HIGH"):
                selector = dict(scope=name, id=m["ID"], resource=target["Target"], fingerprint=misconfig_fingerprint(m))
                if sev == "CRITICAL" or ("misconfiguration", selector) not in approved:
                    code = m["ID"] if plain(m["ID"]) else "unrecognized-check-id"
                    result["blocked"].append(f"{name} {sev} infrastructure finding {code}")
        if target.get("Secrets"):
            result["blocked"].append(f"{name} secret finding requires investigation")


def gate(directories, policy, now, candidate_lock=None, candidate_observability_lock=None, observability_values=None,
         controls_path=None, candidate_metrics_lock=None, metrics_values=None):
    result = dict(evidence_errors=[], blocked=[], vulnerabilities=Counter(), misconfigurations=Counter(), fix_listed=0)
    result["evaluation_scope"] = "pre-promotion" if candidate_lock or candidate_observability_lock or candidate_metrics_lock else "released-lock"
    released = read_json(CHART / "files/images.json")
    locks = read_json(candidate_lock) if candidate_lock else released
    require(set(locks) == {"postgresql", "rabbitmq", "keycloak", "kong", *APP_MODULES},
            "required image lock inventory differs")
    observability_lock = candidate_observability_lock or OBSERVABILITY_CHART / "files/images.json"
    observability = read_json(observability_lock)
    require(set(observability) == set(OBSERVABILITY_BINARIES), "required observability image lock inventory differs")
    for lock in observability.values():
        source = lock["source"].split("@")
        require(len(source) == 2 and plain(source[0]) and source[1].startswith("sha256:")
                and DIGEST.fullmatch(source[1]) and lock["manifest"].startswith("sha256:")
                and DIGEST.fullmatch(lock["manifest"]), "invalid observability image lock")
    observability_values = observability_values or ROOT / "data/phase13-kind/api-values.json"
    metrics_lock = candidate_metrics_lock or METRICS_CHART / "files/images.json"
    metrics = read_json(metrics_lock)
    require(set(metrics) == set(METRICS_BINARIES), "required metrics image lock inventory differs")
    metrics_values = metrics_values or METRICS_CHART / "values.yaml"
    image_inventory = {f"image-{key}": v["source"] for key, v in {**locks, **observability, **metrics}.items()}
    result["image_locks"] = image_inventory
    approved = exceptions(policy, now, image_inventory)
    tracked, untracked = source_inventory()
    paths = tracked | untracked
    entries = {}
    for directory in directories:
        try:
            statuses = read_json(directory / "scan-status.json")
            require(isinstance(statuses, list) and bool(statuses), "missing scan execution status")
            unique([s["scan"] for s in statuses], "duplicate scanner status")
            for entry in statuses:
                name = entry["scan"]
                require(plain(name) and "/" not in name and name not in (".", ".."), "invalid scan name")
                require(entry["status"] in ("scanned", "failed"), "invalid scanner execution status")
                if entry["status"] == "failed":
                    result["evidence_errors"].append(f"{name} scanner execution failed")
                require(name not in METRICS_REPORTS or name not in entries, "ambiguous metrics scan evidence")
                entries[name] = (directory, entry)
        except InvalidEvidence as error:
            result["evidence_errors"].append(str(error))
        except (KeyError, TypeError, ValueError, OSError):
            result["evidence_errors"].append("missing or malformed scan execution index")
    expected = [*image_inventory, "java-poms", "java-recorded-test-classpath",
                *(f"java-{name}" for name in MODULES), *(f"config-{name}" for name in CONFIG),
                "source-control", "source-original"]
    expected += sorted(name for name in entries if name in ("source-control-fallback", "source-original-fallback"))
    databases, controls = set(), {}
    for name in expected:
        try:
            component = name.removeprefix("image-")
            proposed = candidate_lock and name in image_inventory and component in locks and locks[component] != released[component]
            report_name = f"candidate-{component}" if proposed else name
            require(report_name in entries, f"{name} required scan is missing")
            directory, entry = entries[report_name]
            require(entry["status"] == "scanned", f"{name} scan did not succeed")
            report_path = directory / f"{report_name}.json"
            report = validate_report(read_json(report_path), name)
            require(all(entry.get(key) == value for key, value in summary(report).items()),
                    f"{name} report disagrees with its scan execution summary")
            rows = report.get("Results", [])
            if name in image_inventory or name.startswith("java-"):
                databases.add(directory)
            if name in image_inventory:
                image = image_inventory[name]
                meta = report["Metadata"]
                require(report["ArtifactName"] == image and image in meta["RepoDigests"]
                        and (name in METRICS_IMAGE_SCOPES
                             or any(r.get("Class") == "os-pkgs" and r.get("Packages") for r in rows)),
                        f"{name} lacks locked identity or OS package coverage")
                if name in METRICS_IMAGE_SCOPES:
                    require(not any(r.get("Class") == "os-pkgs" for r in rows),
                            f"{name} unexpected OS package report for scratch image")
                elif component in observability:
                    observability_image(directory, report_path, component, observability[component], report)
                elif proposed:
                    candidate_image(directory, report_path, component, locks[component], released[component], meta["ImageID"])
                else:
                    recorded = read_json(directory / "images.json")[component]
                    require(recorded["source"] == image and recorded["platform_manifest"] == locks[component]["manifest"]
                            and recorded["runtime_index"] == image.split("@")[1]
                            and DIGEST.fullmatch(recorded["config"]) and meta["ImageID"] == recorded["scanner_image_id"],
                            f"{name} runtime identity evidence differs from its lock")
                if component in (*APP_MODULES, "keycloak"):
                    require(any(r.get("Type") == "jar" and r.get("Packages") for r in rows),
                            f"{name} embedded Java coverage missing")
            if name == "java-poms":
                require(targets(report, "pom") == {"pom.xml", *(f"{m}/pom.xml" for m in MODULES)},
                        "parent or module POM missing")
            elif name.startswith("java-"):
                require(any(r.get("Type") == "jar" and r.get("Packages") for r in rows),
                        f"{name} package inventory missing")
            if name == "config-helm-rendered":
                require(targets(report, "kubernetes") == {f"{p}.yaml" for p in HELM_PROFILES}, "Helm profile coverage incomplete")
                if candidate_lock:
                    candidate_render(directory, report_path, candidate_lock)
                else:
                    released_business_render(directory, report_path, locks)
            if name == "config-observability-helm":
                require(targets(report, "kubernetes") == {"observability-rendered.yaml"},
                        "observability Helm scanner coverage incomplete")
                observability_render(directory, report_path, observability_lock, observability_values, observability)
            if name == "config-metrics-helm":
                require(targets(report, "kubernetes") == {"metrics-rendered.yaml"},
                        "metrics Helm scanner coverage incomplete")
            if name == "config-dockerfiles":
                require(targets(report, "dockerfile") == {str(p) for p in paths if p.match("*Dockerfile")},
                        "Dockerfile coverage incomplete")
            if name == "config-kind-source":
                require(targets(report, "kubernetes") == {str(p.relative_to("infrastructure/kind")) for p in paths
                        if p.is_relative_to("infrastructure/kind") and p.suffix == ".yml" and p.name != "cluster.yml"},
                        "Kind manifest coverage incomplete")
            if name == "config-terraform":
                require(targets(report, "terraform") == {"infrastructure/terraform"} and
                        read_json(directory / "terraform-validate.json")["valid"] is True,
                        "Terraform scan or native validation missing")
            if name == "config-compose":
                require(set(read_json(directory / "compose-native-checks.json")) ==
                        {"base", "messaging", "identity", "apps", "gateway"}, "native Compose validation missing")
            if name.startswith("config-ansible-"):
                playbook = name.removeprefix("config-ansible-")
                require(playbook in read_json(directory / "ansible-native-checks.json")["playbooks"]
                        and (directory / f"ansible-syntax-{playbook}.log").stat().st_size > 0,
                        f"native {playbook} playbook validation missing")
            if name.startswith("source-control"):
                controls[name] = {(r["Target"], s["StartLine"]) for r in rows for s in r.get("Secrets", [])
                                  if s["RuleID"] == "github-pat"}
            else:
                image = image_inventory.get(name, "@").split("@")[1]
                evaluate(name, report, approved, result, image)
        except InvalidEvidence as error:
            result["evidence_errors"].append(str(error))
        except (KeyError, TypeError, ValueError, AttributeError, OSError, yaml.YAMLError):
            result["evidence_errors"].append(f"{name} required report is missing or malformed")
    try:
        source_dir = entries["source-control"][0]
        coverage = read_json(source_dir / "source-coverage.json")
        source_reports = {"source-original", "source-control"} | ({"source-control-fallback", "source-original-fallback"}
                                                                 if coverage["fallback_files"] else set())
        require(all(entries.get(name, (None,))[0] == source_dir for name in source_reports),
                "source reports must originate from a single assessment run")
        source_check(coverage, controls, paths)
    except InvalidEvidence as error:
        result["evidence_errors"].append(str(error))
    except (KeyError, TypeError, ValueError, OSError):
        result["evidence_errors"].append("source coverage evidence is missing or malformed")
    for directory in sorted(databases):
        try:
            db_valid(read_json(directory / "databases.json"), policy, now)
        except InvalidEvidence as error:
            result["evidence_errors"].append(str(error))
        except (KeyError, TypeError, ValueError, OSError):
            result["evidence_errors"].append("database evidence is missing or malformed")
    try:
        metrics_evidence(entries, metrics, metrics_lock, metrics_values)
    except InvalidEvidence as error:
        result["evidence_errors"].append(str(error))
    except (KeyError, TypeError, ValueError, AttributeError, OSError, yaml.YAMLError):
        result["evidence_errors"].append("metrics assessment evidence is missing or malformed")
    observability_approvals = [entry for entry in policy["approved_exceptions"]
                               if entry["match"]["scope"] in OBSERVABILITY_IMAGE_SCOPES]
    if observability_approvals:
        try:
            observability_controls(controls_path, entries, observability_approvals, now)
        except InvalidEvidence as error:
            result["evidence_errors"].append(str(error))
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
            result["evidence_errors"].append("observability control evidence is missing or malformed")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence", action="append", type=Path, required=True)
    p.add_argument("--candidate-lock", type=Path, help="evaluate a rendered proposal before promotion")
    p.add_argument("--candidate-observability-lock", type=Path, help="evaluate a rendered observability proposal before promotion")
    p.add_argument("--candidate-metrics-lock", type=Path, help="evaluate a proposed metrics image lock")
    p.add_argument("--metrics-values", type=Path, help="values used in the assessed metrics Helm chart")
    p.add_argument("--observability-values", type=Path, help="values used to render the assessed observability Helm chart")
    p.add_argument("--observability-controls", type=Path, help="live control evidence for approved observability dispositions")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    try:
        result = gate(args.evidence, read_json(HERE / "policy.json"), datetime.now(timezone.utc), args.candidate_lock,
                      args.candidate_observability_lock, args.observability_values, args.observability_controls,
                      args.candidate_metrics_lock, args.metrics_values)
    except InvalidEvidence as error:
        print(f"FAIL (invalid policy or inventory) {error}", file=sys.stderr)
        return 2
    except (KeyError, TypeError, ValueError, AttributeError, OSError):
        print("FAIL (invalid policy or inventory)", file=sys.stderr)
        return 2
    status = gate_exit(result)
    result.update(exit_code=status, status="FAIL" if status else "PASS")
    print(f"{result['status']} security gate ({result['evaluation_scope']})")
    for reason, count in sorted(Counter(result["evidence_errors"] + result["blocked"]).items()):
        print(f"  {count}x {reason}")
    print(f"Vulnerabilities {dict(result['vulnerabilities'])}; fix-listed {result['fix_listed']}")
    print(f"Infrastructure findings {dict(result['misconfigurations'])}")
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
