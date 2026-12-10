"""Fail-closed regression tests for Java CI report validation."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET


SOURCE = Path(__file__).with_name("verify-test-reports.py")

MINIMUM = {
    "billing": 6,
    "crm": 13,
    "http-support": 16,
    "inventory": 13,
    "messaging-support": 10,
    "middleware": 36,
}


class ReportValidationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="connectbridge-report-test-"
        )
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.since = time.time_ns()

        scripts = self.root / "scripts/ci"
        scripts.mkdir(parents=True)

        self.validator = scripts / SOURCE.name
        shutil.copyfile(SOURCE, self.validator)

        self.summary = self.root / "summary.json"

        for module, count in MINIMUM.items():
            self.write_report(module, tests=count)

    def report_path(self, module):
        return (
            self.root / "services" / module
            / "target/surefire-reports/TEST-CI.xml"
        )

    def write_report(
        self, module, tests=6,
        failures=0, errors=0, skipped=0
    ):
        path = self.report_path(module)
        path.parent.mkdir(parents=True, exist_ok=True)

        root = ET.Element(
            "testsuite",
            name="CIValidation",
            tests=str(tests),
            failures=str(failures),
            errors=str(errors),
            skipped=str(skipped),
        )

        ET.ElementTree(root).write(
            path, encoding="utf-8", xml_declaration=True
        )

    def run_validator(self):
        return subprocess.run(
            [
                sys.executable,
                str(self.validator),
                "--since-ns", str(self.since),
                "--output", str(self.summary),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def assert_rejected(self):
        result = self.run_validator()
        self.assertEqual(
            result.returncode, 1,
            result.stdout + result.stderr,
        )

    def test_valid_reports(self):
        result = self.run_validator()
        self.assertEqual(
            result.returncode, 0,
            result.stdout + result.stderr,
        )

    def test_missing_report(self):
        self.report_path("billing").rename(
            self.root / "withheld.xml"
        )
        self.assert_rejected()

    def test_stale_report(self):
        old = self.since - 10_000_000_000
        os.utime(
            self.report_path("billing"),
            ns=(old, old),
        )
        self.assert_rejected()

    def test_failed_test(self):
        self.write_report("billing", failures=1)
        self.assert_rejected()

    def test_test_error(self):
        self.write_report("billing", errors=1)
        self.assert_rejected()

    def test_skipped_test(self):
        self.write_report("billing", skipped=1)
        self.assert_rejected()

    def test_insufficient_test_count(self):
        self.write_report("billing", tests=5)
        self.assert_rejected()

    def test_malformed_report(self):
        self.report_path("billing").write_text(
            "<testsuite"
        )
        self.assert_rejected()

    def test_negative_count(self):
        self.write_report("billing", failures=-1)
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
