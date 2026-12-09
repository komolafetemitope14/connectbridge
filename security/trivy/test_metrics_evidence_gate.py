import copy
import unittest

from metrics_evidence import validate_component


class MetricsEvidenceTests(unittest.TestCase):

    def setUp(self):
        source_digest = "sha256:" + "a" * 64
        manifest = "sha256:" + "b" * 64
        config = "sha256:" + "c" * 64
        layer = "sha256:" + "d" * 64

        source = "connectbridge-local/test@" + source_digest

        target = "bin/postgres_exporter"

        self.lock = {
            "source": source,
            "manifest": manifest,
        }

        self.inventory = {
            "config": config,
            "packaged_links": 0,
            "executables": [target],
            "files": {
                target: {
                    "sha256": "sha256:" + "e" * 64,
                    "size": 100,
                    "elf": True,
                    "mode": "0o755",
                }
            },
        }

        self.provenance = {
            "source": source,
            "manifest": manifest,
            "config": config,
            "platform": "linux/amd64",
            "runtime_user": "65534:65534",
            "platform_descriptor": {
                "digest": manifest,
            },
            "filesystem_inventory": copy.deepcopy(
                self.inventory
            ),
            "diff_ids": [layer],
        }

        self.identities = {
            "config": config,
            "repository_digests": [source],
            "reference": "connectbridge-local/test:fixture",
            "diff_ids": [layer],
            "package_counts": {target: 1},
        }

        self.report = {
            "SchemaVersion": 2,
            "ArtifactType": "container_image",
            "ArtifactName": source,
            "Metadata": {
                "ImageID": source_digest,
                "RepoDigests": [source],
                "DiffIDs": [layer],
            },
            "Results": [{
                "Target": target,
                "Type": "gobinary",
                "Packages": [{"Name": "stdlib"}],
            }],
        }

    def validate(self):
        return validate_component(
            "postgres-exporter",
            self.lock,
            self.provenance,
            self.report,
            self.inventory,
            self.identities
        )

    def test_valid_evidence(self):
        self.assertEqual(
            self.validate()["manifest"],
            self.lock["manifest"]
        )

    def test_wrong_manifest(self):
        self.lock["manifest"] = "sha256:" + "f" * 64
        with self.assertRaises(ValueError):
            self.validate()

    def test_wrong_config(self):
        self.identities["config"] = "sha256:" + "f" * 64
        with self.assertRaises(ValueError):
            self.validate()

    def test_wrong_scanner_identity(self):
        self.report["Metadata"]["ImageID"] = "invalid"
        with self.assertRaises(ValueError):
            self.validate()

    def test_wrong_scanner_layers(self):
        self.report["Metadata"]["DiffIDs"] = []
        with self.assertRaises(ValueError):
            self.validate()

    def test_missing_repository_digest(self):
        self.report["Metadata"]["RepoDigests"] = []
        with self.assertRaises(ValueError):
            self.validate()

    def test_missing_package_inventory(self):
        self.report["Results"][0]["Packages"] = []
        with self.assertRaises(ValueError):
            self.validate()

    def test_missing_go_target(self):
        self.report["Results"][0]["Type"] = "other"
        with self.assertRaises(ValueError):
            self.validate()

    def test_duplicate_go_target(self):
        self.report["Results"].append(
            copy.deepcopy(self.report["Results"][0])
        )
        with self.assertRaises(ValueError):
            self.validate()

    def test_unexpected_native_executable(self):
        self.inventory["files"]["bin/busybox"] = {
            "sha256": "sha256:" + "f" * 64,
            "size": 100,
            "elf": True,
            "mode": "0o755",
        }
        self.provenance["filesystem_inventory"] = (
            copy.deepcopy(self.inventory)
        )
        with self.assertRaises(ValueError):
            self.validate()

    def test_packaged_link(self):
        self.inventory["packaged_links"] = 1
        self.provenance["filesystem_inventory"] = (
            copy.deepcopy(self.inventory)
        )
        with self.assertRaises(ValueError):
            self.validate()

    def test_root_runtime_user(self):
        self.provenance["runtime_user"] = "0"
        with self.assertRaises(ValueError):
            self.validate()

    def test_blocking_vulnerabilities(self):
        for severity in ("CRITICAL", "HIGH", "UNKNOWN"):
            with self.subTest(severity=severity):
                self.report["Results"][0]["Vulnerabilities"] = [{
                    "VulnerabilityID": "TEST",
                    "Severity": severity,
                }]
                with self.assertRaises(ValueError):
                    self.validate()

    def test_medium_finding_allowed(self):
        self.report["Results"][0]["Vulnerabilities"] = [{
            "VulnerabilityID": "TEST",
            "Severity": "MEDIUM",
        }]
        self.validate()

    def test_secret_finding(self):
        self.report["Results"][0]["Secrets"] = [
            {"RuleID": "test"}
        ]
        with self.assertRaises(ValueError):
            self.validate()


if __name__ == "__main__":
    unittest.main()
