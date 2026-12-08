"""Container-free unit and synthetic end-to-end checks for the security gate."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import tempfile
import unittest
from unittest.mock import patch

import gate as security_gate
from assess import read_json, summary, write_json
from gate import InvalidEvidence, db_valid, evaluate, exceptions, gate, gate_exit, misconfig_fingerprint, validate_report

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
POLICY = dict(schema=1, maximum_exception_days=90, approved_exceptions=[],
              database_max_age_hours={"db": 48, "java-db": 96})
IMAGE = "sha256:" + "a" * 64
INVENTORY = {"image-keycloak": "local/keycloak@" + IMAGE}
VULN = dict(VulnerabilityID="CVE-2026-0001", Severity="HIGH", PkgName="org.example:library",
            InstalledVersion="1.0", FixedVersion="1.1")
MISCONFIG = dict(ID="KSV-0014", Severity="HIGH", Status="FAIL", Message="Exact fixture resource")


def approval():
    return dict(kind="vulnerability", match=dict(scope="image-keycloak", id=VULN["VulnerabilityID"],
                package=VULN["PkgName"], installed_version="1.0", image_digest=IMAGE),
                approval=dict(status="approved", by="fixture reviewer", reference="fixture-approval", at=NOW.isoformat()),
                expires_at=(NOW + timedelta(days=7)).isoformat(),
                reason="fixture reason", evidence="fixture evidence", compensating_controls="fixture control",
                remediation_status="fixture pending")


def result():
    return dict(blocked=[], vulnerabilities=Counter(), misconfigurations=Counter(), fix_listed=0)


class GateTests(unittest.TestCase):
    def test_medium_is_reported_with_fix(self):
        observed = result()
        evaluate("image-keycloak", {"Results": [{"Vulnerabilities": [dict(VULN, Severity="MEDIUM")]}]},
                 [], observed, IMAGE)
        self.assertEqual(observed["blocked"], [])
        self.assertEqual(observed["vulnerabilities"]["MEDIUM"], 1)
        self.assertEqual(observed["fix_listed"], 1)

    def test_high_requires_exact_approval(self):
        policy = deepcopy(POLICY)
        policy["approved_exceptions"] = [approval()]
        approved = exceptions(policy, NOW, INVENTORY)
        observed = result()
        evaluate("image-keycloak", {"Results": [{"Vulnerabilities": [VULN, dict(VULN, InstalledVersion="1.0.1")]}]},
                 approved, observed, IMAGE)
        self.assertEqual(len(observed["blocked"]), 1)

    def test_critical_and_secret_remain_blocking(self):
        observed = result()
        evaluate("image-keycloak", {"Results": [{"Vulnerabilities": [dict(VULN, Severity="CRITICAL")],
                                                 "Secrets": [{"Match": "synthetic-do-not-log"}]}]},
                 [("vulnerability", approval()["match"])], observed, IMAGE)
        self.assertEqual(len(observed["blocked"]), 2)
        self.assertNotIn("synthetic-do-not-log", str(observed))

    def test_expired_wildcard_and_pending_exceptions_rejected(self):
        for field, value in (("expires_at", NOW.isoformat()), ("package", "*"), ("status", "pending")):
            with self.subTest(field=field):
                policy = deepcopy(POLICY)
                entry = approval()
                parent = {"expires_at": entry, "package": entry["match"], "status": entry["approval"]}[field]
                parent[field] = value
                policy["approved_exceptions"] = [entry]
                with self.assertRaises(InvalidEvidence):
                    exceptions(policy, NOW, INVENTORY)

    def test_infrastructure_match_includes_resource_fingerprint(self):
        observed = result()
        approved = [("misconfiguration", dict(scope="config-helm-rendered", id=MISCONFIG["ID"],
                      resource="identity.yaml", fingerprint=misconfig_fingerprint(MISCONFIG)))]
        evaluate("config-helm-rendered", {"Results": [{"Target": "identity.yaml",
                 "Misconfigurations": [MISCONFIG, dict(MISCONFIG, Message="Another resource")]}]},
                 approved, observed)
        self.assertEqual(len(observed["blocked"]), 1)

    def test_missing_reports_block(self):
        with tempfile.TemporaryDirectory() as directory:
            observed = gate([Path(directory)], POLICY, NOW)
        self.assertIn("image-keycloak required scan is missing", observed["evidence_errors"])

    def test_malformed_and_scanner_suppressed_reports_block(self):
        base = dict(SchemaVersion=2, ArtifactType="filesystem", ArtifactName="fixture")
        for rows in ({}, [{"Target": "fixture", "Misconfigurations": [dict(MISCONFIG, Status="EXCEPTION")]}]):
            with self.assertRaises(InvalidEvidence):
                validate_report(dict(base, Results=rows), "config-fixture")

    def test_database_freshness_uses_data_age(self):
        fields = dict(file_bytes=1, UpdatedAt=NOW.isoformat(), DownloadedAt=NOW.isoformat(),
                      NextUpdate=(NOW + timedelta(days=1)).isoformat())
        metadata = {"db": dict(fields, Version=2), "java-db": dict(fields, Version=1)}
        db_valid(metadata, POLICY, NOW)
        with self.assertRaisesRegex(InvalidEvidence, "stale"):
            db_valid(metadata, POLICY, NOW + timedelta(hours=49))


class GateIntegrationTests(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(workspace)
        self.evidence = self.root / "evidence"
        self.evidence.mkdir()
        self.enterContext(patch.object(security_gate, "ROOT", self.root))
        self.source = Path("fixture.md")
        data = b"Synthetic security gate fixture\n"
        (self.root / self.source).write_bytes(data)
        self.enterContext(patch.object(security_gate, "source_inventory", return_value=({self.source}, set())))
        self.lock = read_json(security_gate.CHART / "files/images.json")
        self.status = {}
        self.policy = deepcopy(POLICY)
        stamp = dict(file_bytes=1, UpdatedAt=NOW.isoformat(), DownloadedAt=NOW.isoformat(),
                     NextUpdate=(NOW + timedelta(days=1)).isoformat())
        write_json(self.evidence / "databases.json", {"db": dict(stamp, Version=2), "java-db": dict(stamp, Version=1)})
        images = {}
        for name, lock in self.lock.items():
            image = lock["source"]
            index = image.split("@")[1]
            images[name] = dict(source=image, runtime_index=index, platform_manifest=lock["manifest"],
                                config=index, scanner_image_id=index)
            rows = [self.target(image, "ubuntu", "os-pkgs")]
            if name in (*security_gate.APP_MODULES, "keycloak"):
                rows.append(self.target("Java", "jar"))
            self.save(f"image-{name}", dict(SchemaVersion=2, ArtifactName=image, ArtifactType="container_image",
                                             Metadata=dict(ImageID=index, RepoDigests=[image]), Results=rows))
        write_json(self.evidence / "images.json", images)
        self.save("java-poms", self.report(*[self.target(p, "pom") for p in (
            "pom.xml", *(f"{name}/pom.xml" for name in security_gate.MODULES))]))
        for name in (*security_gate.MODULES, "recorded-test-classpath"):
            self.save(f"java-{name}", self.report(self.target("Java", "jar")))
        self.save("config-helm-rendered", self.report(*[self.target(f"{p}.yaml", "kubernetes")
                                                        for p in security_gate.HELM_PROFILES]))
        for scope in ("dockerfiles", "kind-source", "compose", "ansible-site", "ansible-configure", "ansible-preflight"):
            self.save(f"config-{scope}", self.report())
        self.save("config-terraform", self.report(self.target("infrastructure/terraform", "terraform")))
        write_json(self.evidence / "terraform-validate.json", dict(valid=True))
        write_json(self.evidence / "compose-native-checks.json", dict.fromkeys(("base", "messaging", "identity", "apps", "gateway")))
        write_json(self.evidence / "ansible-native-checks.json", dict(playbooks=dict.fromkeys(("site", "configure", "preflight"))))
        for name in ("site", "configure", "preflight"):
            (self.evidence / f"ansible-syntax-{name}.log").write_text("Synthetic syntax check\n")
        alias = "fixture.md.py"
        self.save("source-control", self.report(dict(Target=alias, Secrets=[dict(
            RuleID="github-pat", Severity="HIGH", StartLine=data.count(b"\n") + 2)])))
        self.save("source-original", self.report())
        write_json(self.evidence / "source-coverage.json", dict(scan_paths={str(self.source): alias},
                   symlink_aliases={}, covered=1, intended=1, coverage_gaps=[], fallback_files=[],
                   sha256={str(self.source): hashlib.sha256(data).hexdigest()}))

    @staticmethod
    def target(name, kind, target_class="lang-pkgs"):
        return dict(Target=name, Type=kind, Class=target_class, Packages=[dict(Name="fixture")])

    @staticmethod
    def report(*rows):
        return dict(SchemaVersion=2, ArtifactName="synthetic fixture", ArtifactType="filesystem", Results=list(rows))

    def save(self, name, report):
        write_json(self.evidence / f"{name}.json", report)
        self.status[name] = dict(scan=name, status="scanned", **summary(report))

    def update(self, name, field, *rows):
        report = read_json(self.evidence / f"{name}.json")
        report["Results"][0][field] = list(rows)
        self.save(name, report)

    def evaluate(self, clock=NOW, candidate_lock=None):
        write_json(self.evidence / "scan-status.json", list(self.status.values()))
        return gate([self.evidence], self.policy, clock, candidate_lock)

    def assert_exit(self, expected, message=None):
        observed = self.evaluate()
        self.assertEqual(gate_exit(observed), expected, observed)
        if message:
            self.assertTrue(any(message in finding for finding in observed["blocked"] + observed["evidence_errors"]))
        return observed

    def approve(self, **match):
        entry = approval()
        entry["match"].update(image_digest=self.lock["keycloak"]["source"].split("@")[1], **match)
        self.policy["approved_exceptions"] = [entry]
        return entry

    def test_complete_evidence_passes_and_reports_nonblocking_findings(self):
        self.update("image-keycloak", "Vulnerabilities", dict(VULN, Severity="MEDIUM"), dict(VULN, Severity="LOW"))
        self.update("config-helm-rendered", "Misconfigurations", dict(MISCONFIG, Severity="LOW"))
        observed = self.assert_exit(0)
        self.assertEqual(observed["vulnerabilities"], {"MEDIUM": 1, "LOW": 1})
        self.assertEqual(observed["misconfigurations"], {"LOW": 1})
        self.assertEqual(observed["fix_listed"], 2)

    def test_critical_blocks_with_exact_exception(self):
        self.approve()
        self.update("image-keycloak", "Vulnerabilities", dict(VULN, Severity="CRITICAL"))
        self.assert_exit(1, "CRITICAL vulnerability")

    def test_unapproved_high_blocks(self):
        self.update("image-keycloak", "Vulnerabilities", VULN)
        self.assert_exit(1, "HIGH vulnerability")

    def test_exact_high_exception_can_pass(self):
        self.approve()
        self.update("image-keycloak", "Vulnerabilities", VULN)
        self.assert_exit(0)

    def test_different_package_version_is_outside_exact_scope(self):
        self.approve(installed_version="1.0.1")
        self.update("image-keycloak", "Vulnerabilities", VULN)
        self.assert_exit(1, "HIGH vulnerability")

    def test_wrong_image_exception_is_invalid(self):
        self.approve()["match"]["image_digest"] = IMAGE
        with self.assertRaisesRegex(InvalidEvidence, "locked image digest"):
            self.evaluate()

    def test_expired_exception_is_invalid(self):
        self.approve()["expires_at"] = NOW.isoformat()
        with self.assertRaisesRegex(InvalidEvidence, "expired"):
            self.evaluate()

    def test_pending_exception_is_invalid(self):
        self.approve()["approval"]["status"] = "pending"
        with self.assertRaisesRegex(InvalidEvidence, "approval is missing"):
            self.evaluate()

    def test_high_and_critical_infrastructure_block(self):
        self.update("config-helm-rendered", "Misconfigurations", MISCONFIG, dict(MISCONFIG, Severity="CRITICAL"))
        self.assertEqual(len(self.assert_exit(1)["blocked"]), 2)

    def test_secret_in_original_source_blocks_but_marker_is_ignored(self):
        self.save("source-original", self.report(dict(Target="fixture.md.py", Secrets=[dict(
                  RuleID="github-pat", Severity="HIGH", Match="fixture-only-secret-text")])))
        observed = self.assert_exit(1, "source-original secret finding")
        self.assertNotIn("fixture-only-secret-text", str(observed))

    def test_failed_scanner_exit_is_evidence_error(self):
        self.status["image-crm"]["status"] = "failed"
        self.assert_exit(2, "scanner execution failed")

    def test_missing_report_is_evidence_error(self):
        (self.evidence / "image-crm.json").unlink()
        self.assert_exit(2, "image-crm required report")

    def test_malformed_report_is_evidence_error(self):
        (self.evidence / "image-crm.json").write_text("{invalid}")
        self.assert_exit(2, "image-crm required report")

    def test_missing_helm_target_is_evidence_error(self):
        self.save("config-helm-rendered", self.report(self.target("app.yaml", "kubernetes")))
        self.assert_exit(2, "Helm profile coverage incomplete")

    def test_image_identity_mismatch_is_evidence_error(self):
        report = read_json(self.evidence / "image-keycloak.json")
        report["Metadata"]["RepoDigests"] = ["local/keycloak@" + IMAGE]
        self.save("image-keycloak", report)
        self.assert_exit(2, "lacks locked identity")

    def test_stale_database_and_policy_failure_are_distinguished(self):
        self.update("image-keycloak", "Vulnerabilities", VULN)
        self.assert_exit(1)
        observed = self.evaluate(NOW + timedelta(hours=49))
        self.assertEqual(gate_exit(observed), 2)
        self.assertIn("db vulnerability intelligence is stale", observed["evidence_errors"])
        self.assertTrue(observed["blocked"])

    def test_changed_source_is_evidence_error(self):
        (self.root / self.source).write_text("Unscanned synthetic edit\n")
        self.assert_exit(2, "source bytes changed")

    def test_candidate_scope_accepts_verified_report_and_rejects_mutated_report(self):
        lock_path = self.root / "candidate.json"
        staged = deepcopy(self.lock)
        original = staged["keycloak"]
        image = f"candidate/keycloak@{IMAGE}"
        staged["keycloak"] = dict(source=image, manifest=IMAGE)
        write_json(lock_path, staged)
        report = read_json(self.evidence / "image-keycloak.json")
        report.update(ArtifactName=image, Metadata=dict(ImageID=IMAGE, RepoDigests=[image]))
        self.save("candidate-keycloak", report)
        path = self.evidence / "candidate-keycloak.json"
        write_json(self.evidence / "provenance-keycloak.json", dict(digest_reference=image, manifest=IMAGE, config=IMAGE,
                   base_source=original["source"], base_platform_manifest=original["manifest"], report=path.name,
                   report_sha256=security_gate.sha256(path)))
        rendered = self.evidence / "rendered"
        rendered.mkdir()
        checksums = {}
        for profile in security_gate.HELM_PROFILES:
            doc = rendered / f"{profile}.yaml"
            doc.write_text("# Synthetic render\n")
            checksums[doc.name] = security_gate.sha256(doc)
        write_json(self.evidence / "candidate-render-evidence.json", dict(lock_sha256=security_gate.sha256(lock_path),
                   report_sha256=security_gate.sha256(self.evidence / "config-helm-rendered.json"), renders=checksums))
        observed = self.evaluate(candidate_lock=lock_path)
        self.assertEqual(observed["evaluation_scope"], "pre-promotion")
        self.assertEqual(gate_exit(observed), 0, observed)
        self.assert_exit(2, "candidate Helm evidence cannot substitute for the released render")
        path.write_bytes(path.read_bytes() + b"\n")
        observed = self.evaluate(candidate_lock=lock_path)
        self.assertEqual(gate_exit(observed), 2, observed)
        self.assertTrue(any("checksum" in error for error in observed["evidence_errors"]))


if __name__ == "__main__":
    unittest.main()
