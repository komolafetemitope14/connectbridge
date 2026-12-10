"""Regression tests for portable CI security enforcement."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "ci_security_gate",
    Path(__file__).with_name("security-gate.py"),
)

ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class SecurityGateTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data))

    def fixture(self):
        report = {
            "SchemaVersion": 2,
            "ArtifactType": "filesystem",
            "ArtifactName": "fixture",
            "Results": [],
        }

        status = {
            "scan": "source-original",
            "status": "scanned",
            **ci.summary(report),
        }

        self.write("source-original.json", report)
        self.write("scan-status.json", [status])

        return report, status

    def test_valid_report(self):
        self.fixture()

        reports = ci.load_reports(
            self.root, {"source-original"}
        )

        self.assertEqual(set(reports), {"source-original"})

    def test_missing_required_scan(self):
        self.fixture()

        with self.assertRaises(ci.InvalidEvidence):
            ci.load_reports(
                self.root,
                {"source-original", "source-control"},
            )

    def test_duplicate_scan(self):
        _, status = self.fixture()

        self.write("scan-status.json", [status, status])

        with self.assertRaises(ci.InvalidEvidence):
            ci.load_reports(
                self.root, {"source-original"}
            )

    def test_failed_scanner(self):
        _, status = self.fixture()
        status["status"] = "failed"

        self.write("scan-status.json", [status])

        with self.assertRaises(ci.InvalidEvidence):
            ci.load_reports(
                self.root, {"source-original"}
            )

    def test_summary_mismatch(self):
        _, status = self.fixture()
        status["secrets"] = 1

        self.write("scan-status.json", [status])

        with self.assertRaises(ci.InvalidEvidence):
            ci.load_reports(
                self.root, {"source-original"}
            )

    def test_invalid_schema(self):
        report, _ = self.fixture()
        report["SchemaVersion"] = 99

        self.write("source-original.json", report)

        with self.assertRaises(ci.InvalidEvidence):
            ci.load_reports(
                self.root, {"source-original"}
            )

    def test_missing_evidence_fails_closed(self):
        result = ci.assess(
            self.root, self.root, {}, None
        )

        self.assertEqual(ci.gate_exit(result), 2)

    def test_critical_and_high_block(self):
        for severity in ("HIGH", "CRITICAL"):
            with self.subTest(severity=severity):
                result = {
                    "evidence_errors": [],
                    "blocked": [],
                    "vulnerabilities": ci.Counter(),
                    "misconfigurations": ci.Counter(),
                    "fix_listed": 0,
                }

                report = {
                    "Results": [{
                        "Target": "fixture.jar",
                        "Vulnerabilities": [{
                            "Severity": severity,
                            "VulnerabilityID": "CVE-TEST",
                            "PkgName": "fixture",
                            "InstalledVersion": "1.0",
                        }],
                    }],
                }

                ci.evaluate("java-crm", report, [], result)

                self.assertEqual(ci.gate_exit(result), 1)

    def test_secret_blocks(self):
        result = {
            "evidence_errors": [],
            "blocked": [],
            "vulnerabilities": ci.Counter(),
            "misconfigurations": ci.Counter(),
            "fix_listed": 0,
        }

        ci.evaluate(
            "source-original",
            {"Results": [{"Secrets": [{"RuleID": "test"}]}]},
            [],
            result,
        )

        self.assertEqual(ci.gate_exit(result), 1)

    def test_coverage_failure_propagates(self):
        self.write(
            "source-coverage.json",
            {"fallback_files": []},
        )

        with patch.object(
            ci, "load_reports", return_value={}
        ), patch.object(
            ci,
            "check_source",
            side_effect=ci.InvalidEvidence("coverage gap"),
        ):
            result = ci.assess(
                self.root, self.root, {}, None
            )

        self.assertEqual(ci.gate_exit(result), 2)


if __name__ == "__main__":
    unittest.main()
