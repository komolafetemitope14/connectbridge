#!/usr/bin/env python3
"""Validate fresh ConnectBridge Maven regression evidence."""

import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]

MINIMUM_TESTS = {
    "billing": 6,
    "crm": 13,
    "http-support": 16,
    "inventory": 13,
    "messaging-support": 10,
    "middleware": 36,
}

FIELDS = ("tests", "failures", "errors", "skipped")


def validate(since_ns):
    problems = []
    modules = {}
    total = dict.fromkeys(FIELDS, 0)
    report_count = 0

    for module, minimum in MINIMUM_TESTS.items():
        directory = (
            ROOT / "services" / module
            / "target" / "surefire-reports"
        )

        reports = sorted(directory.glob("TEST-*.xml"))
        counts = dict.fromkeys(FIELDS, 0)

        if not reports:
            problems.append(f"{module}: no test reports")

        for report in reports:
            report_count += 1

            if report.stat().st_mtime_ns < since_ns:
                problems.append(
                    f"Stale report: {report.relative_to(ROOT)}"
                )
                continue

            try:
                suite = ET.parse(report).getroot()

                if suite.tag != "testsuite":
                    raise ValueError("Expected testsuite root")

                values = {
                    key: int(suite.attrib[key])
                    for key in FIELDS
                }

                if any(value < 0 for value in values.values()):
                    raise ValueError("Negative test count")

            except (ET.ParseError, ValueError, KeyError) as exc:
                problems.append(
                    f"Invalid report: {report.relative_to(ROOT)}: "
                    f"{exc}"
                )
                continue

            for key in FIELDS:
                counts[key] += values[key]

        if counts["tests"] < minimum:
            problems.append(
                f"{module}: expected at least {minimum} tests, "
                f"found {counts['tests']}"
            )

        for key in ("failures", "errors", "skipped"):
            if counts[key]:
                problems.append(
                    f"{module}: {key}={counts[key]}"
                )

        modules[module] = counts

        for key in FIELDS:
            total[key] += counts[key]

    return {
        "status": "FAIL" if problems else "PASS",
        "report_count": report_count,
        "minimum_expected_tests": sum(MINIMUM_TESTS.values()),
        "modules": modules,
        "totals": total,
        "problems": problems,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--since-ns", type=int, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.since_ns <= 0:
        parser.error("--since-ns must be positive")

    result = validate(args.since_ns)
    rendered = json.dumps(result, indent=2)

    print(rendered)

    if args.output:
        args.output.parent.mkdir(
            parents=True, exist_ok=True
        )
        args.output.write_text(rendered + "\n")

    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
