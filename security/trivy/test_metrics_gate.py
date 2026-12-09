"""Regression tests for metrics vulnerability enforcement."""
import unittest
from collections import Counter

from gate import evaluate, gate_exit


class MetricsSeverityTests(unittest.TestCase):
    def evaluate_severity(self, scope, severity):
        result = dict(
            evidence_errors=[],
            blocked=[],
            vulnerabilities=Counter(),
            misconfigurations=Counter(),
            fix_listed=0,
        )
        report = {
            "Results": [{
                "Target": "bin/test",
                "Vulnerabilities": [{
                    "Severity": severity,
                    "VulnerabilityID": "CVE-TEST-0001",
                    "PkgName": "stdlib",
                    "InstalledVersion": "v1.0.0",
                    "FixedVersion": "1.0.1",
                }],
            }],
        }
        evaluate(
            scope, report, [], result,
            "sha256:" + "a" * 64
        )
        return gate_exit(result)

    def test_prometheus_unknown_blocks(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-prometheus", "UNKNOWN"
            ), 1
        )

    def test_exporter_unknown_blocks(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-postgres-exporter", "UNKNOWN"
            ), 1
        )

    def test_existing_unknown_behavior_preserved(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-loki", "UNKNOWN"
            ), 0
        )

    def test_metrics_critical_blocks(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-prometheus", "CRITICAL"
            ), 1
        )

    def test_metrics_high_blocks(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-postgres-exporter", "HIGH"
            ), 1
        )

    def test_metrics_medium_remains_reportable(self):
        self.assertEqual(
            self.evaluate_severity(
                "image-prometheus", "MEDIUM"
            ), 0
        )


if __name__ == "__main__":
    unittest.main()
