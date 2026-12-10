"""Regression tests for isolated CI fixture generation."""

import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


SOURCE = Path(__file__).with_name("generate-fixtures.py")

SPEC = importlib.util.spec_from_file_location(
    "ci_fixture_generator", SOURCE
)

GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


class FixtureGenerationTests(unittest.TestCase):

    def setUp(self):
        parent = GENERATOR.ROOT / "logs/phase14"
        parent.mkdir(parents=True, exist_ok=True)

        self.temp = tempfile.TemporaryDirectory(
            prefix="fixture-unit-", dir=parent
        )

        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def generate(self, name):
        target = self.root / name
        GENERATOR.generate(target)

        values = dict(
            line.split("=", 1)
            for line in (target / "ci.env").read_text().splitlines()
        )

        definitions = json.loads(
            (target / "definitions.json").read_text()
        )

        return target, values, definitions

    def test_credential_count_and_uniqueness(self):
        _, values, _ = self.generate("one")

        passwords = [
            values[key] for key in GENERATOR.KEYS
        ]

        self.assertEqual(len(passwords), 12)
        self.assertEqual(len(set(passwords)), 12)

        for password in passwords:
            self.assertRegex(password, r"^[0-9a-f]{64}$")

    def test_independent_runs(self):
        _, first, _ = self.generate("one")
        _, second, _ = self.generate("two")

        for key in GENERATOR.KEYS:
            self.assertNotEqual(first[key], second[key])

    def test_private_permissions(self):
        target, _, _ = self.generate("one")

        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        self.assertEqual(
            (target / "ci.env").stat().st_mode & 0o777,
            0o600,
        )
        self.assertEqual(
            (target / "definitions.json").stat().st_mode & 0o777,
            0o444,
        )

    def test_overwrite_rejected(self):
        target, _, _ = self.generate("one")
        original = (target / "ci.env").read_bytes()

        with self.assertRaises(FileExistsError):
            GENERATOR.generate(target)

        self.assertEqual(
            (target / "ci.env").read_bytes(),
            original,
        )

    def test_broker_topology(self):
        _, _, definitions = self.generate("one")

        self.assertEqual(len(definitions["users"]), 3)
        self.assertEqual(len(definitions["exchanges"]), 3)
        self.assertEqual(len(definitions["queues"]), 10)

        for queue in definitions["queues"]:
            self.assertTrue(queue["durable"])
            self.assertEqual(
                queue["arguments"]["x-queue-type"],
                "quorum",
            )

    def test_broker_password_hashes(self):
        _, values, definitions = self.generate("one")

        for user in definitions["users"]:
            decoded = base64.b64decode(user["password_hash"])
            salt = decoded[:4]

            key = f"CB_RABBIT_{user['name'].upper()}_PASSWORD"

            expected = hashlib.sha256(
                salt + values[key].encode()
            ).digest()

            self.assertEqual(decoded[4:], expected)

    def test_output_boundary(self):
        with self.assertRaises(ValueError):
            GENERATOR.generate(
                GENERATOR.ROOT / "deployment/docker/ci-test"
            )


if __name__ == "__main__":
    unittest.main()
