#!/usr/bin/env python3
"""Enforce portable CI configuration security policy."""

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "security/trivy"))

from assess import CHART, OBSERVABILITY_CHART, METRICS_CHART
from gate import (
    InvalidEvidence,
    evaluate,
    exceptions,
    gate_exit,
    misconfig_fingerprint,
    require,
    validate_report,
)

SCOPES = ("helm", "terraform", "dockerfiles")

PROFILES = (
    "data", "identity", "messaging", "app", "gateway",
    "observability", "metrics",
)

HELM_TARGETS = {
    f"connectbridge-{profile}.yaml"
    for profile in PROFILES
}

from helm_evidence import verify as verify_helm_evidence

SCANNER_VERSION = "0.76.2"
SCANNER_SHA256 = (
    "6a972c69606c7b3ea4c6bdcc6fc9332ea9ad38381624310c1e85cc77345909f3"
)

SCAN_FLAGS = [
    "--config", "",
    "--skip-version-check",
    "--disable-telemetry",
    "--skip-check-update",
    "--ignorefile", "",
    "--format", "json",
    "--exit-code", "0",
]

BOUND_FILES = {
    "input-inventory.json",
    "configuration-summary.json",
    "scanner-version.txt",
    "scanner-sha256.txt",
    "render-source.txt",
    "helm-integrity.json",
    "scan-status.json",
    *(f"{scope}.{suffix}"
      for scope in SCOPES
      for suffix in ("json", "log")),
}


def regular_file(path):
    require(
        path.is_file()
        and not path.is_symlink()
        and path.resolve() == path.absolute(),
        f"Invalid evidence file: {path}",
    )
    return path


def digest(path):
    return hashlib.sha256(
        regular_file(path).read_bytes()
    ).hexdigest()


def unique_object(pairs):
    result = {}

    for key, value in pairs:
        require(
            key not in result,
            f"Duplicate JSON key: {key}",
        )
        result[key] = value

    return result


def read_json(path):
    return json.loads(
        regular_file(path).read_text(),
        object_pairs_hook=unique_object,
    )


def read_text(path):
    return regular_file(path).read_text()


def timestamp(value):
    parsed = datetime.fromisoformat(value)

    require(
        parsed.tzinfo is not None,
        "Timestamp lacks timezone",
    )

    return parsed


def verify_manifest(directory, now):
    require(
        read_text(
            directory / "final-exit-code.txt"
        ).strip() == "0",
        "Configuration assessment did not succeed",
    )

    manifest = read_json(
        directory / "assessment-integrity.json"
    )

    require(
        type(manifest["schema"]) is int
        and manifest["schema"] == 1,
        "Unsupported assessment integrity schema",
    )

    require(
        manifest["evaluation_scope"]
        == "portable-ci-configuration",
        "Assessment evaluation scope differs",
    )

    require(
        manifest["scanner_version"] == SCANNER_VERSION,
        "Scanner version differs",
    )

    require(
        manifest["scan_flags"] == SCAN_FLAGS,
        "Scanner flags differ",
    )

    require(
        0 <= (now - timestamp(manifest["completed_at"])).total_seconds() <= 7200,
        "Assessment evidence is stale or future-dated",
    )

    require(
        set(manifest["checksums"]) == BOUND_FILES,
        "Bound evidence inventory differs",
    )

    for name, checksum in manifest["checksums"].items():
        require(
            digest(directory / name) == checksum,
            f"Evidence checksum differs: {name}",
        )

    return manifest


def verify_scanner(directory, manifest):
    scanner_hash, scanner_name = read_text(
        directory / "scanner-sha256.txt"
    ).strip().split(maxsplit=1)

    require(
        re.fullmatch(r"[0-9a-f]{64}", scanner_hash)
        is not None,
        "Invalid scanner checksum",
    )

    require(
        scanner_hash == manifest["scanner_sha256"]
        and scanner_hash == SCANNER_SHA256,
        "Scanner manifest checksum differs",
    )

    scanner = Path(scanner_name)

    require(
        scanner.is_absolute(),
        "Scanner path is not absolute",
    )

    require(
        digest(scanner) == scanner_hash,
        "Scanner executable checksum differs",
    )

    require(
        f"Version: {SCANNER_VERSION}"
        in read_text(
            directory / "scanner-version.txt"
        ).splitlines(),
        "Recorded scanner version differs",
    )

    for scope in SCOPES:
        log = read_text(directory / f"{scope}.log")

        require(
            "Falling back to embedded checks"
            in log,
            f"Embedded checks not established: {scope}",
        )

    return scanner_hash


def discover_inputs(root, render):
    expected = {}

    for name in HELM_TARGETS:
        expected[f"input/helm/{name}"] = (
            render / name
        ).relative_to(root).as_posix()

    raw = subprocess.check_output(
        [
            "git", "ls-files", "-z",
            "--cached", "--others", "--exclude-standard",
        ],
        cwd=root,
    )

    paths = {
        Path(item.decode())
        for item in raw.split(b"\0")
        if item
    }

    for path in sorted(paths):
        if (
            path.is_relative_to("infrastructure/terraform")
            and path.suffix in {".tf", ".tfvars"}
        ):
            category = "terraform"

        elif (
            path.name == "Dockerfile"
            or path.name.startswith("Dockerfile.")
            or path.name.endswith(".Dockerfile")
        ):
            category = "dockerfiles"

        else:
            continue

        expected[
            f"input/{category}/{path.as_posix()}"
        ] = path.as_posix()

    return expected


def verify_inputs(directory, root, render, manifest):
    require(
        render.parent == root / "logs/phase14"
        and render.name.startswith("ci-helm-"),
        "Invalid Helm evidence directory",
    )

    require(
        read_text(
            render / "final-exit-code.txt"
        ).strip() == "0",
        "Helm render execution failed",
    )

    require(
        Path(
            read_text(
                directory / "render-source.txt"
            ).strip()
        ) == render,
        "Assessment render source differs",
    )

    inventory = read_json(
        directory / "input-inventory.json"
    )

    files = inventory["files"]

    expected = discover_inputs(root, render)

    require(
        set(files) == set(expected),
        "Independent configuration input inventory differs",
    )

    actual = {
        path.relative_to(directory).as_posix()
        for path in (directory / "input").rglob("*")
        if path.is_file() or path.is_symlink()
    }

    require(
        actual == set(expected),
        "Copied configuration input inventory differs",
    )

    require(
        type(manifest["input_count"]) is int
        and manifest["input_count"] == len(expected),
        "Assessment input count differs",
    )

    counts = Counter()

    for name, source in sorted(expected.items()):
        entry = files[name]

        require(
            set(entry) == {"source", "sha256"},
            f"Malformed inventory entry: {name}",
        )

        require(
            entry["source"] == source,
            f"Configuration source differs: {name}",
        )

        require(
            digest(directory / name) == entry["sha256"],
            f"Copied configuration changed: {name}",
        )

        require(
            digest(root / source) == entry["sha256"],
            f"Original configuration changed: {name}",
        )

        counts[Path(name).parts[1]] += 1

    require(
        counts["helm"] == len(PROFILES)
        and counts["terraform"] > 0
        and counts["dockerfiles"] > 0,
        "Incomplete configuration input inventory",
    )

    require(
        inventory["helm_releases"] == counts["helm"]
        and inventory["terraform_files"] == counts["terraform"]
        and inventory["dockerfiles"] == counts["dockerfiles"],
        "Recorded configuration input counts differ",
    )

    return expected, counts


def configuration_summary(report):
    counts = Counter()
    findings = []

    for target in report["Results"]:
        for finding in target.get("Misconfigurations", []):
            if finding["Status"] != "FAIL":
                continue

            counts[finding["Severity"]] += 1

            findings.append({
                "target": target["Target"],
                "id": finding["ID"],
                "severity": finding["Severity"],
                "title": finding.get("Title"),
            })

    return {
        "result_targets": len(report["Results"]),
        "severity": dict(counts),
        "findings": findings,
    }


def load_reports(directory, expected, manifest):
    statuses = read_json(directory / "scan-status.json")

    require(
        [row["scan"] for row in statuses] == list(SCOPES),
        "Scanner execution inventory differs",
    )

    recorded = read_json(
        directory / "configuration-summary.json"
    )

    require(
        set(recorded) == set(SCOPES),
        "Configuration summary inventory differs",
    )

    expected_targets = {
        "helm": HELM_TARGETS,
        "terraform": {"infrastructure/terraform"},
        "dockerfiles": {
            Path(name).relative_to(
                "input/dockerfiles"
            ).as_posix()
            for name in expected
            if name.startswith("input/dockerfiles/")
        },
    }

    reports = {}

    for row in statuses:
        scope = row["scan"]

        require(
            row["status"] == "scanned"
            and type(row["exit_code"]) is int
            and row["exit_code"] == 0,
            f"Scanner execution failed: {scope}",
        )

        require(
            timestamp(row["completed_at"])
            <= timestamp(manifest["completed_at"]),
            f"Invalid scanner completion time: {scope}",
        )

        for suffix in ("json", "log"):
            name = f"{scope}.{suffix}"

            field = (
                "report_sha256"
                if suffix == "json"
                else "log_sha256"
            )

            require(
                row[field] == manifest["checksums"][name],
                f"Scanner evidence checksum differs: {name}",
            )

        report = validate_report(
            read_json(directory / f"{scope}.json"),
            f"config-{scope}",
        )

        targets = [
            target["Target"]
            for target in report["Results"]
        ]

        require(
            len(targets) == len(set(targets)),
            f"Duplicate report target: {scope}",
        )

        require(
            set(targets) == expected_targets[scope],
            f"Report target coverage differs: {scope}",
        )

        for target in report["Results"]:
            require(
                target.get("Class") == "config",
                f"Unexpected result class: {scope}",
            )

            require(
                target.get("Type") == {
                    "helm": "kubernetes",
                    "terraform": "terraform",
                    "dockerfiles": "dockerfile",
                }[scope],
                f"Unexpected result type: {scope}",
            )

        require(
            configuration_summary(report) == recorded[scope],
            f"Configuration summary differs: {scope}",
        )

        reports[scope] = report

    return reports


def normalize_reports(reports):
    normalized = {}

    for scope, report in reports.items():
        for original in report["Results"]:
            target = deepcopy(original)

            if scope == "helm":
                profile = target["Target"].removeprefix(
                    "connectbridge-"
                ).removesuffix(".yaml")

                require(
                    profile in PROFILES,
                    "Unexpected Helm profile",
                )

                if profile in {"observability", "metrics"}:
                    canonical = f"config-{profile}-helm"
                    target["Target"] = (
                        f"{profile}-rendered.yaml"
                    )

                else:
                    canonical = "config-helm-rendered"
                    target["Target"] = f"{profile}.yaml"

            else:
                canonical = f"config-{scope}"

            if canonical not in normalized:
                normalized[canonical] = {
                    **report,
                    "Results": [],
                }

            normalized[canonical]["Results"].append(target)

    return normalized


def locked_images():
    inventory = {}

    for chart in (
        CHART, OBSERVABILITY_CHART, METRICS_CHART
    ):
        locks = read_json(chart / "files/images.json")

        for component, entry in locks.items():
            scope = f"image-{component}"

            require(
                scope not in inventory,
                f"Duplicate image scope: {scope}",
            )

            inventory[scope] = entry["source"]

    require(len(inventory) == 13, "Image lock coverage differs")
    return inventory


def configuration_policy(policy):
    """Select exceptions applicable to portable configuration CI.

    Container vulnerability exceptions remain subject to the
    independent full release security gate.
    """
    scoped = deepcopy(policy)
    selected = []
    excluded = []

    entries = policy["approved_exceptions"]

    require(
        isinstance(entries, list),
        "Invalid exception inventory",
    )

    for entry in entries:
        kind = entry["kind"]

        require(
            kind in {"vulnerability", "misconfiguration"},
            "Unsupported exception kind",
        )

        if kind == "misconfiguration":
            selected.append(entry)
        else:
            require(
                entry["match"]["scope"].startswith("image-"),
                "Unexpected vulnerability exception scope",
            )
            excluded.append(entry)

    scoped["approved_exceptions"] = deepcopy(selected)

    return scoped, excluded


def validate_approvals(policy, now):
    scoped, _ = configuration_policy(policy)

    approved = exceptions(
        scoped, now, locked_images()
    )

    for entry in scoped["approved_exceptions"]:

        review = timestamp(entry["review_at"])
        accepted = timestamp(entry["approval"]["at"])
        expires = timestamp(entry["expires_at"])

        require(
            accepted <= review < expires,
            "Configuration exception review window invalid",
        )

        require(
            now < review,
            "Configuration exception review overdue",
        )

    return approved


def assess(directory, render, policy, now, root=ROOT):
    result = {
        "schema": 1,
        "evaluation_scope": "portable-ci-configuration",
        "evaluated_at": now.isoformat(),
        "assessment_source": str(directory),
        "evidence_errors": [],
        "blocked": [],
        "vulnerabilities": Counter(),
        "misconfigurations": Counter(),
        "fix_listed": 0,
        "accepted_exceptions": [],
    }

    try:
        manifest = verify_manifest(directory, now)

        result["assessment_integrity_sha256"] = digest(
            directory / "assessment-integrity.json"
        )

        result["scanner_sha256"] = verify_scanner(
            directory, manifest
        )

        result["checks_source"] = "embedded"

        helm_manifest = verify_helm_evidence(root, render, now)
        require(
            digest(render / "helm-integrity.json")
            == digest(directory / "helm-integrity.json"),
            "Helm evidence binding differs",
        )
        require(
            timestamp(helm_manifest["completed_at"])
            <= timestamp(manifest["completed_at"]),
            "Helm evidence postdates assessment",
        )

        expected, counts = verify_inputs(
            directory, root, render, manifest
        )

        result["input_counts"] = dict(counts)

        reports = load_reports(
            directory, expected, manifest
        )

        normalized = normalize_reports(reports)

        scoped, excluded = configuration_policy(policy)

        result["exception_policy_scope"] = "misconfiguration-only"
        result["excluded_vulnerability_exception_count"] = len(excluded)
        result["excluded_vulnerability_exception_scopes"] = sorted({
            entry["match"]["scope"] for entry in excluded
        })
        result["full_release_security_evaluated"] = False

        approved = validate_approvals(scoped, now)

        result["validated_exception_count"] = len(approved)

        result["canonical_scopes"] = {
            name: [
                target["Target"]
                for target in report["Results"]
            ]
            for name, report in normalized.items()
        }

        for name, report in normalized.items():
            evaluate(name, report, approved, result)

            for target in report["Results"]:
                for finding in target.get(
                    "Misconfigurations", []
                ):
                    if (
                        finding["Status"] != "FAIL"
                        or finding["Severity"] != "HIGH"
                    ):
                        continue

                    selector = {
                        "scope": name,
                        "resource": target["Target"],
                        "id": finding["ID"],
                        "fingerprint": misconfig_fingerprint(
                            finding
                        ),
                    }

                    if ("misconfiguration", selector) in approved:
                        result["accepted_exceptions"].append(
                            selector
                        )

    except InvalidEvidence as error:
        result["evidence_errors"].append(str(error))

    except (
        KeyError, TypeError, ValueError,
        AttributeError, OSError,
        subprocess.SubprocessError,
    ) as error:
        result["evidence_errors"].append(
            f"Missing or malformed configuration evidence: "
            f"{type(error).__name__}"
        )

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--configuration", type=Path, required=True
    )

    parser.add_argument(
        "--render", type=Path, required=True
    )

    parser.add_argument(
        "--output", type=Path, required=True
    )

    args = parser.parse_args()

    policy_path = ROOT / "security/trivy/policy.json"

    try:
        policy = read_json(policy_path)

        result = assess(
            args.configuration.absolute(),
            args.render.absolute(),
            policy,
            datetime.now(timezone.utc),
        )

        result["policy_sha256"] = digest(policy_path)

    except (
        InvalidEvidence, OSError, ValueError, TypeError
    ) as error:
        result = {
            "evaluation_scope": "portable-ci-configuration",
            "evidence_errors": [
                f"Invalid policy evidence: {type(error).__name__}"
            ],
            "blocked": [],
        }

    status = gate_exit(result)

    result["exit_code"] = status

    result["status"] = {
        0: "PASS",
        1: "BLOCKED",
        2: "INVALID_EVIDENCE",
    }[status]

    payload = json.dumps(result, indent=2) + "\n"

    with args.output.open("x") as output:
        output.write(payload)

    print(payload, end="")

    return status


if __name__ == "__main__":
    sys.exit(main())
