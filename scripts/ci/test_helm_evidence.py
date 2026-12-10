import tempfile
import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path

import helm_evidence as evidence


class HelmEvidenceTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.output = self.root / "output"
        self.output.mkdir()

        for name in evidence.CHARTS:
            chart = self.root / name
            chart.mkdir(parents=True)
            (chart / "Chart.yaml").write_text("name: test\n")

        for name in evidence.EXTRA:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("fixture\n")

        for profile in evidence.PROFILES:
            path = self.output / f"connectbridge-{profile}.yaml"
            path.write_text("fixture\n")

        self.target = self.root / "linked-config.txt"
        self.target.write_text("original\n")

        self.link = (
            self.root / evidence.CHARTS[0] / "linked-config"
        )

        self.link.symlink_to(self.target)

    def prepare(self):
        evidence.capture(self.root, self.output)
        evidence.finalize(self.root, self.output)

    def verify(self, now=None):
        return evidence.verify(
            self.root,
            self.output,
            now or datetime.now(timezone.utc),
        )

    def test_valid_evidence(self):
        self.prepare()
        self.assertEqual(self.verify()["schema"], 1)

    def test_modified_link_target(self):
        self.prepare()
        self.target.write_text("modified\n")

        with self.assertRaises(ValueError):
            self.verify()

    def test_modified_render(self):
        self.prepare()

        path = self.output / "connectbridge-app.yaml"
        path.write_text("modified\n")

        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_render(self):
        self.prepare()

        (self.output / "connectbridge-app.yaml").unlink()

        with self.assertRaises(ValueError):
            self.verify()

    def test_stale_evidence(self):
        self.prepare()

        with self.assertRaises(ValueError):
            self.verify(
                datetime.now(timezone.utc)
                + timedelta(hours=3)
            )

    def test_future_evidence(self):
        self.prepare()

        with self.assertRaises(ValueError):
            self.verify(
                datetime.now(timezone.utc)
                - timedelta(hours=1)
            )

    def test_source_changed_during_render(self):
        evidence.capture(self.root, self.output)
        self.target.write_text("changed\n")

        with self.assertRaises(ValueError):
            evidence.finalize(self.root, self.output)

    def test_external_link_rejected(self):
        self.link.unlink()
        self.link.symlink_to("/etc/passwd")

        with self.assertRaises(ValueError):
            evidence.source_inventory(self.root)

    def test_duplicate_json_key_rejected(self):
        self.prepare()

        path = self.output / "helm-integrity.json"
        path.write_text('{"schema":1,"schema":2}')

        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
