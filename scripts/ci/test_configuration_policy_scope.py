"""Regression tests for portable configuration policy isolation."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]

spec = importlib.util.spec_from_file_location(
    "configuration_gate",
    ROOT / "scripts/ci/configuration-gate.py",
)

gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class ConfigurationPolicyScopeTests(unittest.TestCase):

    def setUp(self):
        self.policy = json.loads(
            (ROOT / "security/trivy/policy.json").read_text()
        )

        self.config = [
            row for row in self.policy["approved_exceptions"]
            if row["kind"] == "misconfiguration"
        ]

        self.images = [
            row for row in self.policy["approved_exceptions"]
            if row["kind"] == "vulnerability"
        ]

        self.assertTrue(self.config)
        self.assertTrue(self.images)

        self.now = max(
            datetime.fromisoformat(row["approval"]["at"])
            for row in self.config
        ) + timedelta(seconds=1)

    def test_configuration_scope(self):
        scoped, excluded = gate.configuration_policy(self.policy)

        self.assertEqual(scoped["approved_exceptions"], self.config)
        self.assertEqual(excluded, self.images)

    def test_original_policy_unchanged(self):
        original = deepcopy(self.policy)

        scoped, _ = gate.configuration_policy(self.policy)
        scoped["approved_exceptions"].clear()

        self.assertEqual(self.policy, original)

    def test_overdue_image_review_isolated(self):
        policy = deepcopy(self.policy)

        for row in policy["approved_exceptions"]:
            if (
                row["kind"] == "vulnerability"
                and "review_at" in row
            ):
                row["review_at"] = self.now.isoformat()

        approved = gate.validate_approvals(policy, self.now)

        self.assertEqual(len(approved), len(self.config))

    def test_configuration_review_remains_enforced(self):
        policy = deepcopy(self.policy)

        for row in policy["approved_exceptions"]:
            if row["kind"] == "misconfiguration":
                row["review_at"] = self.now.isoformat()

        with self.assertRaises(gate.InvalidEvidence):
            gate.validate_approvals(policy, self.now)

    def test_configuration_expiry_remains_enforced(self):
        policy = deepcopy(self.policy)

        for row in policy["approved_exceptions"]:
            if row["kind"] == "misconfiguration":
                row["expires_at"] = self.now.isoformat()

        with self.assertRaises(gate.InvalidEvidence):
            gate.validate_approvals(policy, self.now)

    def test_invalid_exception_kind_rejected(self):
        policy = deepcopy(self.policy)

        policy["approved_exceptions"][0]["kind"] = "invalid"

        with self.assertRaises(gate.InvalidEvidence):
            gate.configuration_policy(policy)

    def test_invalid_vulnerability_scope_rejected(self):
        policy = deepcopy(self.policy)

        for row in policy["approved_exceptions"]:
            if row["kind"] == "vulnerability":
                row["match"]["scope"] = "invalid-scope"
                break

        with self.assertRaises(gate.InvalidEvidence):
            gate.configuration_policy(policy)

    def test_full_release_still_rejects_overdue_reviews(self):
        policy = deepcopy(self.policy)

        now = max(
            datetime.fromisoformat(row["approval"]["at"])
            for row in policy["approved_exceptions"]
        ) + timedelta(seconds=1)

        for row in policy["approved_exceptions"]:
            if (
                row["kind"] == "vulnerability"
                and "review_at" in row
            ):
                row["review_at"] = now.isoformat()

        with self.assertRaisesRegex(
            gate.InvalidEvidence,
            "observability exception review is overdue",
        ):
            gate.exceptions(
                policy,
                now,
                gate.locked_images(),
            )


if __name__ == "__main__":
    unittest.main()
