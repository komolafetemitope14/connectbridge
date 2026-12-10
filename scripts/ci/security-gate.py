#!/usr/bin/env python3
"""Evaluate portable source and Java CI security evidence."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "security" / "trivy"))

from assess import read_json, source_inventory, summary
from gate import (
    MODULES,
    InvalidEvidence,
    db_valid,
    evaluate,
    gate_exit,
    require,
    source_check,
    targets,
    validate_report,
)

SOURCE_REQUIRED = {
    "source-control",
    "source-original",
}

SOURCE_FALLBACK = {
    "source-control-fallback",
    "source-original-fallback",
}

JAVA_REQUIRED = {
    "java-poms",
    "java-recorded-test-classpath",
    *(f"java-{module}" for module in MODULES),
}


def load_reports(directory, expected):
    statuses = read_json(directory / "scan-status.json")

    require(
        isinstance(statuses, list) and bool(statuses),
        "Missing scan execution status",
    )

    names = [entry["scan"] for entry in statuses]

    require(
        len(names) == len(set(names)),
        "Duplicate scan execution status",
    )

    require(
        set(names) == expected,
        "Required scan inventory differs",
    )

    reports = {}

    for entry in statuses:
        name = entry["scan"]

        require(
            entry["status"] == "scanned",
            f"{name} scanner execution failed",
        )

        report = validate_report(
            read_json(directory / f"{name}.json"),
            name,
        )

        require(
            all(
                entry.get(key) == value
                for key, value in summary(report).items()
            ),
            f"{name} report summary differs",
        )

        reports[name] = report

    return reports


def check_java(directory, reports, policy, now):
    db_valid(
        read_json(directory / "databases.json"),
        policy,
        now,
    )

    require(
        targets(reports["java-poms"], "pom")
        == {"pom.xml", *(f"{m}/pom.xml" for m in MODULES)},
        "Parent or module POM coverage missing",
    )

    for name in JAVA_REQUIRED - {"java-poms"}:
        require(
            any(
                row.get("Type") == "jar"
                and row.get("Packages")
                for row in reports[name].get("Results", [])
            ),
            f"{name} package inventory missing",
        )

    artifacts = read_json(directory / "java-artifacts.json")

    require(
        set(artifacts) == set(MODULES),
        "Java module artifact inventory differs",
    )

    for module, data in artifacts.items():
        require(
            type(data["pom_records"]) is int
            and data["pom_records"] > 0,
            f"{module} POM inventory missing",
        )

        require(
            isinstance(data["unrecognized_embedded_jars"], list)
            and not data["unrecognized_embedded_jars"],
            f"{module} unrecognized embedded dependencies",
        )

        require(
            isinstance(data["embedded_jars"], list),
            f"{module} malformed embedded JAR inventory",
        )

        if module in {"crm", "inventory", "billing", "middleware"}:
            require(
                bool(data["embedded_jars"]),
                f"{module} embedded dependencies missing",
            )

        require(
            isinstance(data["recorded_test_classpath_jars"], list)
            and bool(data["recorded_test_classpath_jars"]),
            f"{module} test classpath missing",
        )

    classpath = read_json(
        directory / "java-test-classpath-coverage.json"
    )

    require(
        type(classpath["resolved"]) is int
        and classpath["resolved"] > 0,
        "Resolved test dependencies missing",
    )

    for field in ("missing", "unrecognized"):
        require(
            isinstance(classpath[field], list)
            and not classpath[field],
            f"Test classpath {field} dependencies",
        )


def check_source(directory, reports, coverage):
    controls = {}

    for name, report in reports.items():
        if name.startswith("source-control"):
            controls[name] = {
                (row["Target"], secret["StartLine"])
                for row in report.get("Results", [])
                for secret in row.get("Secrets", [])
                if secret["RuleID"] == "github-pat"
            }

    tracked, untracked = source_inventory()

    source_check(
        coverage,
        controls,
        tracked | untracked,
    )


def assess(source_dir, java_dir, policy, now):
    result = {
        "evaluation_scope": "portable-ci-source-java",
        "evidence_errors": [],
        "blocked": [],
        "vulnerabilities": Counter(),
        "misconfigurations": Counter(),
        "fix_listed": 0,
    }

    try:
        coverage = read_json(
            source_dir / "source-coverage.json"
        )

        expected = SOURCE_REQUIRED.copy()

        if coverage["fallback_files"]:
            expected |= SOURCE_FALLBACK

        source_reports = load_reports(source_dir, expected)

        check_source(source_dir, source_reports, coverage)

        java_reports = load_reports(java_dir, JAVA_REQUIRED)

        check_java(java_dir, java_reports, policy, now)

        for name, report in {
            **source_reports,
            **java_reports,
        }.items():
            if name.startswith("source-control"):
                continue

            evaluate(name, report, [], result)

    except InvalidEvidence as error:
        result["evidence_errors"].append(str(error))

    except (
        KeyError, TypeError, ValueError,
        AttributeError, OSError,
    ):
        result["evidence_errors"].append(
            "Missing or malformed CI security evidence"
        )

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--java", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)

    args = parser.parse_args()

    policy = read_json(
        ROOT / "security/trivy/policy.json"
    )

    result = assess(
        args.source,
        args.java,
        policy,
        datetime.now(timezone.utc),
    )

    status = gate_exit(result)

    result["exit_code"] = status
    result["status"] = "PASS" if status == 0 else "FAIL"

    args.output.write_text(
        json.dumps(result, indent=2) + "\n"
    )

    print(json.dumps(result, indent=2))

    return status


if __name__ == "__main__":
    sys.exit(main())
