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

from assess import CHART, ROOT, SEVERITIES, read_json, source_inventory, summary

HERE = Path(__file__).resolve().parent
APP_MODULES = ("crm", "inventory", "billing", "middleware")
MODULES = (*APP_MODULES, "http-support", "messaging-support")
CONFIG = ("helm-rendered", "kind-source", "dockerfiles", "terraform", "compose",
          "ansible-site", "ansible-configure", "ansible-preflight")
HELM_PROFILES = ("identity", "app", "gateway", "data", "messaging")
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
        exact = {"scope", "id", "package", "installed_version", "image_digest"} if kind == "vulnerability" else {
            "scope", "id", "resource", "fingerprint"}
        identity = entry["match"]
        require(kind in ("vulnerability", "misconfiguration") and set(identity) == exact
                and all(plain(v) for v in identity.values()), "exception selector must be exact")
        scope = identity["scope"]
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
        name = "source-control-fallback" if path in fallback else "source-control"
        require((scanned[path], raw.count(b"\n") + 2) in reports[name], "source positive-control evidence is incomplete")


def misconfig_fingerprint(row):
    text = row.get("Message", "")
    require(isinstance(text, str) and bool(text), "misconfiguration finding lacks resource evidence")
    return hashlib.sha256(text.encode()).hexdigest()


def sha256(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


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


def gate_exit(result):
    return 2 if result["evidence_errors"] else (1 if result["blocked"] else 0)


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
            if sev == "CRITICAL" or (sev == "HIGH" and ("vulnerability", selector) not in approved):
                code = v["VulnerabilityID"] if plain(v["VulnerabilityID"]) else "unrecognized-advisory-id"
                result["blocked"].append(f"{name} {sev} vulnerability {code}")
        for m in target.get("Misconfigurations", []):
            if m["Status"] != "FAIL":
                continue
            sev = m["Severity"]
            result["misconfigurations"][sev] += 1
            if sev in ("CRITICAL", "HIGH"):
                selector = dict(scope=name, id=m["ID"], resource=target["Target"], fingerprint=misconfig_fingerprint(m))
                if ("misconfiguration", selector) not in approved:
                    code = m["ID"] if plain(m["ID"]) else "unrecognized-check-id"
                    result["blocked"].append(f"{name} {sev} infrastructure finding {code}")
        if target.get("Secrets"):
            result["blocked"].append(f"{name} secret finding requires investigation")


def gate(directories, policy, now, candidate_lock=None):
    result = dict(evidence_errors=[], blocked=[], vulnerabilities=Counter(), misconfigurations=Counter(), fix_listed=0)
    result["evaluation_scope"] = "pre-promotion" if candidate_lock else "released-lock"
    released = read_json(CHART / "files/images.json")
    locks = read_json(candidate_lock) if candidate_lock else released
    image_inventory = {f"image-{key}": v["source"] for key, v in locks.items()}
    require(set(locks) == {"postgresql", "rabbitmq", "keycloak", "kong", *APP_MODULES},
            "required image lock inventory differs")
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
                entries[name] = (directory, entry)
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
            proposed = candidate_lock and name in image_inventory and locks[component] != released[component]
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
                        and any(r.get("Class") == "os-pkgs" and r.get("Packages") for r in rows),
                        f"{name} lacks locked identity or OS package coverage")
                if proposed:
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
                    require(not (directory / "candidate-render-evidence.json").exists(),
                            "candidate Helm evidence cannot substitute for the released render")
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
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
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
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence", action="append", type=Path, required=True)
    p.add_argument("--candidate-lock", type=Path, help="evaluate a rendered proposal before promotion")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    try:
        result = gate(args.evidence, read_json(HERE / "policy.json"), datetime.now(timezone.utc), args.candidate_lock)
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
