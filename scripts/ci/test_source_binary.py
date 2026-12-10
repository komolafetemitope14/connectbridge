import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "security/trivy"))

from source_binary import (
    APPROVED,
    source_bytes,
    binary_record,
    validate_png,
)


class BinaryCoverageTests(unittest.TestCase):

    def test_text_unchanged(self):
        raw = b"ordinary source\n"
        self.assertEqual(source_bytes("example.py", raw), raw)

    def test_unapproved_path_not_projected(self):
        raw = b"binary content"
        self.assertEqual(source_bytes("other.png", raw), raw)

    def test_invalid_png_rejected(self):
        with self.assertRaises(ValueError):
            validate_png(b"invalid")

    def test_approved_images(self):
        for name in APPROVED:
            with self.subTest(name=name):
                raw = (ROOT / name).read_bytes()
                record = binary_record(name, raw)
                self.assertEqual(
                    record["original_sha256"], APPROVED[name]
                )
                self.assertNotEqual(source_bytes(name, raw), raw)

    def test_modified_image_rejected(self):
        for name in APPROVED:
            raw = (ROOT / name).read_bytes()
            with self.assertRaises(ValueError):
                source_bytes(name, raw + b"modified")

    def test_truncated_image_rejected(self):
        for name in APPROVED:
            raw = (ROOT / name).read_bytes()
            with self.assertRaises(ValueError):
                source_bytes(name, raw[:-1])

    def test_no_binary_record_for_text(self):
        self.assertIsNone(binary_record("source.py", b"text"))


if __name__ == "__main__":
    unittest.main()
