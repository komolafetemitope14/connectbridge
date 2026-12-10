"""Regression tests for shared configuration enforcement."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0, str(ROOT / "security" / "trivy")
)

from gate import (
    evaluate,
    gate_exit,
    misconfig_fingerprint,
)


class ConfigurationEngineTests(unittest.TestCase):

    def setUp(self):
        self.scope = "config-helm-rendered"
        self.resource = "app.yaml"

        self.finding = {
            "ID": "KSV-0109",
            "Severity": "HIGH",
            "Status": "FAIL",
            "Message": "Synthetic configuration finding",
        }

        self.selector = {
            "scope": self.scope,
            "id": self.finding["ID"],
            "resource": self.resource,
            "fingerprint": misconfig_fingerprint(
                self.finding
            ),
        }

    def run_gate(
        self,
        approved=None,
        scope=None,
        resource=None,
        secrets=None,
    ):
        report = {
            "Results": [{
                "Target": resource or self.resource,
                "Misconfigurations": [self.finding],
                "Secrets": secrets or [],
            }]
        }

        result = {
            "evidence_errors": [],
            "blocked": [],
            "vulnerabilities": Counter(),
            "misconfigurations": Counter(),
            "fix_listed": 0,
        }

        evaluate(
            scope or self.scope,
            report,
            approved or [],
            result,
        )

        return gate_exit(result), result

    def approved(self):
        return [
            ("misconfiguration", self.selector.copy())
        ]

    def test_high_without_exception_blocks(self):
        status, result = self.run_gate()
        self.assertEqual(status, 1)
        self.assertEqual(len(result["blocked"]), 1)

    def test_high_exact_exception_passes(self):
        status, result = self.run_gate(self.approved())
        self.assertEqual(status, 0)
        self.assertEqual(result["misconfigurations"]["HIGH"], 1)

    def test_critical_without_exception_blocks(self):
        self.finding["Severity"] = "CRITICAL"
        status, _ = self.run_gate()
        self.assertEqual(status, 1)

    def test_critical_exact_exception_still_blocks(self):
        self.finding["Severity"] = "CRITICAL"
        status, result = self.run_gate(self.approved())
        self.assertEqual(status, 1)
        self.assertEqual(len(result["blocked"]), 1)
        self.assertEqual(
            result["misconfigurations"]["CRITICAL"], 1
        )

    def test_changed_fingerprint_blocks(self):
        self.finding["Message"] = "Changed configuration"
        status, _ = self.run_gate(self.approved())
        self.assertEqual(status, 1)

    def test_wrong_resource_blocks(self):
        status, _ = self.run_gate(
            self.approved(),
            resource="data.yaml",
        )
        self.assertEqual(status, 1)

    def test_wrong_scope_blocks(self):
        status, _ = self.run_gate(
            self.approved(),
            scope="config-observability-helm",
        )
        self.assertEqual(status, 1)

    def test_wrong_check_id_blocks(self):
        self.finding["ID"] = "KSV-9999"
        status, _ = self.run_gate(self.approved())
        self.assertEqual(status, 1)

    def test_metrics_high_blocks(self):
        status, _ = self.run_gate(
            self.approved(),
            scope="config-metrics-helm",
            resource="metrics-rendered.yaml",
        )
        self.assertEqual(status, 1)

    def test_medium_is_recorded(self):
        self.finding["Severity"] = "MEDIUM"
        status, result = self.run_gate()
        self.assertEqual(status, 0)
        self.assertEqual(
            result["misconfigurations"]["MEDIUM"], 1
        )

    def test_low_is_recorded(self):
        self.finding["Severity"] = "LOW"
        status, result = self.run_gate()
        self.assertEqual(status, 0)
        self.assertEqual(
            result["misconfigurations"]["LOW"], 1
        )

    def test_passing_check_is_not_counted(self):
        self.finding["Status"] = "PASS"
        status, result = self.run_gate()
        self.assertEqual(status, 0)
        self.assertFalse(result["misconfigurations"])

    def test_secret_finding_blocks(self):
        status, _ = self.run_gate(
            self.approved(),
            secrets=[{"RuleID": "synthetic-test"}],
        )
        self.assertEqual(status, 1)

    def test_evidence_error_takes_precedence(self):
        self.assertEqual(
            gate_exit({
                "evidence_errors": ["Invalid evidence"],
                "blocked": ["Blocking finding"],
            }),
            2,
        )


if __name__ == "__main__":
    unittest.main()
