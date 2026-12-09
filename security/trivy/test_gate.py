"""Container-free unit and synthetic end-to-end checks for the security gate."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

import yaml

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
        self.obs_lock_path = security_gate.OBSERVABILITY_CHART / "files/images.json"
        self.obs_locks = read_json(self.obs_lock_path)
        self.obs_values = self.root / "values.json"
        self.controls_path = None
        write_json(self.obs_values, {})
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
        observed = {}
        deployments = []
        for name, lock in self.obs_locks.items():
            image = lock["source"]
            index = image.split("@")[1]
            manifest = lock["manifest"]
            self.save(f"image-{name}", dict(SchemaVersion=2, ArtifactName=image, ArtifactType="container_image",
                      Metadata=dict(ImageID=index, RepoDigests=[image]), Results=[
                          self.target(image, "ubuntu", "os-pkgs"),
                          self.target(security_gate.OBSERVABILITY_BINARIES[name], "gobinary")]))
            observed[name] = dict(source=image, runtime_target=manifest, platform_manifest=manifest,
                                  runtime_tag=f"docker.io/connectbridge-local/{name}:lock-{index[7:]}",
                                  config=index, report_sha256=security_gate.sha256(self.evidence / f"image-{name}.json"))
            deployments.append(dict(kind="Deployment", metadata=dict(name=name, namespace="connectbridge-observability"),
                                    spec=dict(replicas=1, template=dict(spec=dict(containers=[
                                        dict(name=name, image=f"docker.io/connectbridge-local/{name}:lock-{index[7:]}",
                                             imagePullPolicy="Never")])))))
        write_json(self.evidence / "observability-images.json", observed)
        self.obs_render = self.evidence / "observability-rendered.yaml"
        self.obs_render.write_text(yaml.safe_dump_all(deployments))
        self.save("config-observability-helm", self.report(self.target(self.obs_render.name, "kubernetes")))
        self.bind_observability_render()
        self.create_metrics_evidence()
        self.save("java-poms", self.report(*[self.target(p, "pom") for p in (
            "pom.xml", *(f"{name}/pom.xml" for name in security_gate.MODULES))]))
        for name in (*security_gate.MODULES, "recorded-test-classpath"):
            self.save(f"java-{name}", self.report(self.target("Java", "jar")))
        self.save("config-helm-rendered", self.report(*[self.target(f"{p}.yaml", "kubernetes")
                                                        for p in security_gate.HELM_PROFILES]))
        self.create_business_render()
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

    def create_business_render(self):
        self.business_render = self.evidence / "rendered"
        self.business_render.mkdir()
        topology = yaml.safe_load((security_gate.CHART / "files/topology.yaml").read_text())
        for profile, names in topology["profiles"].items():
            resources = []
            for name in names:
                component = "postgresql" if name == "identity-db" else name
                digest = self.lock[component]["source"].split("@sha256:")[1]
                image = f"docker.io/connectbridge-local/{component}:lock-{digest}"
                container = dict(name=name, image=image, imagePullPolicy="Never")
                resources.append(dict(kind="Deployment", metadata=dict(name=name, namespace=f"connectbridge-{profile}"),
                                      spec=dict(template=dict(spec=dict(containers=[container])))))
            (self.business_render / f"{profile}.yaml").write_text(yaml.safe_dump_all(resources))
        self.bind_business_render()

    def bind_business_render(self):
        write_json(self.evidence / "business-render-evidence.json", dict(
            lock_sha256=security_gate.sha256(security_gate.CHART / "files/images.json"),
            chart_sha256=security_gate.business_chart_hashes(),
            report_sha256=security_gate.sha256(self.evidence / "config-helm-rendered.json"),
            renders={path.name: security_gate.sha256(path) for path in self.business_render.glob("*.yaml")}))

    def create_metrics_evidence(self):
        provenance_dir = security_gate.METRICS_PROVENANCE
        self.metrics_chart = self.root / "connectbridge-metrics"
        shutil.copytree(security_gate.METRICS_CHART, self.metrics_chart)
        self.enterContext(patch.object(security_gate, "METRICS_CHART", self.metrics_chart))
        self.metrics_lock = self.metrics_chart / "files/images.json"
        shutil.copyfile(provenance_dir / "minimal-images.json", self.metrics_lock)
        locks = read_json(self.metrics_lock)
        packaging = read_json(provenance_dir / "minimal-provenance.json")
        self.metrics_coverage = self.evidence / "metrics-filesystem-coverage.json"
        write_json(self.metrics_coverage, {name: record["filesystem_inventory"] for name, record in packaging.items()})
        for pattern in ("*.Dockerfile", "*.patch"):
            for recipe in provenance_dir.glob(pattern):
                path = self.root / recipe.relative_to(provenance_dir.parents[3])
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(recipe, path)
        identities = {}
        for name, lock in locks.items():
            source = lock["source"]
            manifest = lock["manifest"]
            record = packaging[name]
            config = record["config"]
            report_name = f"image-{name}"
            rows = [self.target(binary, "gobinary") for binary in sorted(security_gate.METRICS_BINARIES[name])]
            for row in rows:
                row["Packages"] *= record["package_counts"][row["Target"]]
            self.save(report_name, dict(SchemaVersion=2, ArtifactName=source, ArtifactType="container_image",
                      Metadata=dict(ImageID=config, RepoDigests=[source], DiffIDs=record["diff_ids"]), Results=rows))
            index = source.split("@sha256:")[1]
            identities[name] = dict(reference=source, source=source, config=config, runtime_target=manifest,
                                    platform_manifest=manifest, runtime_tag=f"docker.io/connectbridge-local/{name}:lock-{index}",
                                    repository_digests=[source], diff_ids=record["diff_ids"],
                                    package_counts=record["package_counts"])
        self.metrics_inventory = self.evidence / "metrics-images.json"
        write_json(self.metrics_inventory, identities)
        (self.evidence / "metrics-image-identities.log").write_text("Synthetic identity verification")
        self.metrics_render = self.evidence / "metrics-rendered.yaml"
        inventory = yaml.safe_load((self.metrics_chart / "files/targets.yaml").read_text())
        jobs = {"prometheus", *(row["name"] for group in inventory.values() for row in group)}
        values_path = self.metrics_chart / "values.yaml"
        values = yaml.safe_load(values_path.read_text())
        values["alerting"]["enabled"] = True
        values_path.write_text(yaml.safe_dump(values))
        rules = (self.metrics_chart / "files/alerts.yaml").read_text().rstrip("\n")
        scrape_config = yaml.safe_dump(dict(rule_files=["/etc/connectbridge/alerts.yaml"],
                                            scrape_configs=[dict(job_name=name) for name in sorted(jobs)]))
        resources = [dict(kind="ConfigMap", metadata=dict(name="prometheus-config", namespace="connectbridge-metrics"),
                          data={"prometheus.yml": scrape_config, "alerts.yaml": rules})]
        for name, component in security_gate.METRICS_WORKLOADS.items():
            container = dict(name=component, image=identities[component]["runtime_tag"], imagePullPolicy="Never")
            template = dict(spec=dict(containers=[container]))
            if name == "prometheus":
                checksum = hashlib.sha256((scrape_config + "\n" + rules).encode()).hexdigest()
                template["metadata"] = dict(annotations={"checksum/config": checksum})
                template["spec"]["volumes"] = [dict(name="config", configMap=dict(name="prometheus-config"))]
                container["volumeMounts"] = [dict(name="config", mountPath="/etc/connectbridge", readOnly=True)]
                container["args"] = ["--config.file=/etc/connectbridge/prometheus.yml", "--storage.tsdb.path=/prometheus",
                                     f"--storage.tsdb.retention.time={values['retentionTime']}",
                                     f"--storage.tsdb.retention.size={values['retentionSize']}",
                                     "--web.listen-address=0.0.0.0:9090"]
            resources.append(dict(kind="Deployment", metadata=dict(name=name, namespace="connectbridge-metrics"),
                                  spec=dict(replicas=1, template=template)))
        self.metrics_render.write_text(yaml.safe_dump_all(resources))
        self.save("config-metrics-helm", self.report(self.target(self.metrics_render.name, "kubernetes")))
        for name in security_gate.METRICS_REPORTS:
            (self.evidence / f"{name}.log").write_text("Synthetic successful invocation")
        self.bind_metrics()

    def bind_metrics(self):
        self.bind_metrics_images()
        write_json(self.evidence / "metrics-render-evidence.json", dict(
            lock_sha256=security_gate.sha256(self.metrics_lock), chart_sha256=security_gate.metrics_chart_hashes(),
            values_sha256=security_gate.sha256(self.metrics_chart / "values.yaml"),
            render_sha256=security_gate.sha256(self.metrics_render),
            report_sha256=security_gate.sha256(self.evidence / "config-metrics-helm.json")))
        self.bind_metrics_assessment()

    def bind_metrics_images(self):
        identities = read_json(self.metrics_inventory)
        for name, identity in identities.items():
            identity["report_sha256"] = security_gate.sha256(self.evidence / f"image-{name}.json")
            identity["filesystem_inventory_sha256"] = security_gate.sha256(self.metrics_coverage)
        write_json(self.metrics_inventory, identities)

    def bind_metrics_assessment(self):
        file_names = {"databases.json", self.metrics_coverage.name, self.metrics_inventory.name,
                      "metrics-image-identities.log", "metrics-render-evidence.json",
                      *(f"{name}.{ext}" for name in security_gate.METRICS_REPORTS for ext in ("json", "log"))}
        write_json(self.evidence / "metrics-assessment.json", dict(
            scan_flags=security_gate.METRICS_IMAGE_FLAGS,
            build_sha256=security_gate.sha256(security_gate.METRICS_PROVENANCE / "provenance.json"),
            packaging_sha256=security_gate.sha256(security_gate.METRICS_PROVENANCE / "minimal-provenance.json"),
            checksums={file: security_gate.sha256(self.evidence / file) for file in file_names}))

    @staticmethod
    def target(name, kind, target_class="lang-pkgs"):
        return dict(Target=name, Type=kind, Class=target_class, Packages=[dict(Name="fixture")])

    @staticmethod
    def report(*rows):
        return dict(SchemaVersion=2, ArtifactName="synthetic fixture", ArtifactType="filesystem", Results=list(rows))

    def save(self, name, report):
        path = self.evidence / f"{name}.json"
        write_json(path, report)
        self.status[name] = dict(scan=name, status="scanned", **summary(report))
        if name == "config-helm-rendered" and hasattr(self, "business_render"):
            self.bind_business_render()

        inventory = self.evidence / "observability-images.json"
        component = name.removeprefix("image-")
        if inventory.exists() and name.startswith("image-") and component in self.obs_locks:
            data = read_json(inventory)
            data[component]["report_sha256"] = security_gate.sha256(path)
            write_json(inventory, data)

    def bind_observability_render(self):
        write_json(self.evidence / "observability-render-evidence.json", dict(
            lock_sha256=security_gate.sha256(self.obs_lock_path), chart_sha256=security_gate.observability_chart_hashes(),
            render_sha256=security_gate.sha256(self.obs_render), values_sha256=security_gate.sha256(self.obs_values),
            report_sha256=security_gate.sha256(self.evidence / "config-observability-helm.json")))

    def update(self, name, field, *rows):
        report = read_json(self.evidence / f"{name}.json")
        report["Results"][0][field] = list(rows)
        self.save(name, report)

    def evaluate(self, clock=NOW, candidate_lock=None, candidate_observability_lock=None, candidate_metrics_lock=None):
        write_json(self.evidence / "scan-status.json", list(self.status.values()))
        return gate([self.evidence], self.policy, clock, candidate_lock, candidate_observability_lock, self.obs_values,
                    self.controls_path, candidate_metrics_lock)

    def bind_observability_controls(self):
        self.controls_path = self.root / "controls.json"
        image = read_json(self.evidence / "observability-images.json")
        write_json(self.controls_path, dict(status="verified", verified_at=NOW.isoformat(), network_policies=5,
                   render_sha256=security_gate.sha256(self.obs_render), report_sha256=image["alloy"]["report_sha256"],
                   config_sha256=security_gate.sha256(self.obs_lock_path.parent / "config.alloy").split(":")[1],
                   cri_config=image["alloy"]["config"], alloy_runtime_image=image["alloy"]["runtime_tag"],
                   alloy_binary_sha256=IMAGE, grafana_runtime_image=image["grafana"]["runtime_tag"]))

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

    def test_observability_high_blocks_and_exact_approval_passes(self):
        self.update("image-alloy", "Vulnerabilities", VULN)
        self.assert_exit(1, "image-alloy HIGH vulnerability")
        entry = approval()
        scope = "image-alloy"
        source = self.obs_locks["alloy"]["source"]
        entry["match"].update(scope=scope, image_digest=source.split("@")[1], target=source)
        entry["review_at"] = (NOW + timedelta(days=1)).isoformat()
        self.policy["approved_exceptions"] = [entry]
        self.assert_exit(2, "require live control evidence")
        self.bind_observability_controls()
        self.assert_exit(0)
        controls = read_json(self.controls_path)
        write_json(self.controls_path, dict(controls, alloy_runtime_image="different-image"))
        self.assert_exit(2, "control evidence differs")
        write_json(self.controls_path, controls)
        valid_review = entry["review_at"]
        entry["review_at"] = entry["expires_at"]
        with self.assertRaisesRegex(InvalidEvidence, "review is outside"):
            self.evaluate()
        entry["review_at"] = valid_review

        review_clock = NOW + timedelta(days=1)
        self.assertEqual(
            gate_exit(self.evaluate(
                clock=review_clock - timedelta(seconds=1)
            )), 0
        )
        for clock in (
            review_clock,
            review_clock + timedelta(seconds=1),
        ):
            with self.assertRaisesRegex(
                InvalidEvidence,
                "observability exception review is overdue"
            ):
                self.evaluate(clock=clock)
        self.update(scope, "Vulnerabilities", dict(VULN, InstalledVersion="1.1"))
        self.assert_exit(2, "control evidence differs")
        self.bind_observability_controls()
        self.assert_exit(1, "image-alloy HIGH vulnerability")
        report = read_json(self.evidence / f"{scope}.json")
        report["Results"][0].pop("Vulnerabilities")
        report["Results"][1]["Vulnerabilities"] = [VULN]
        self.save(scope, report)
        self.bind_observability_controls()
        self.assert_exit(1, "image-alloy HIGH vulnerability")
        del entry["match"]["target"]
        with self.assertRaisesRegex(InvalidEvidence, "selector must be exact"):
            self.evaluate()

    def test_released_gate_requires_all_observability_reports(self):
        del self.status["image-loki"]
        self.assert_exit(2, "image-loki required scan is missing")

    def test_observability_gate_requires_embedded_binary_scan(self):
        report = read_json(self.evidence / "image-grafana.json")
        report["Results"].pop()
        self.save("image-grafana", report)
        self.assert_exit(2, "image-grafana embedded Go coverage missing")

    def test_observability_rejects_wrong_candidate_image_and_render(self):
        candidate = self.root / "candidate-observability.json"
        proposal = deepcopy(self.obs_locks)
        proposal["grafana"]["source"] = "grafana/grafana@" + IMAGE
        write_json(candidate, proposal)
        observed = self.evaluate(candidate_observability_lock=candidate)
        self.assertEqual(gate_exit(observed), 2)
        self.assertIn("image-grafana lacks locked identity or OS package coverage", observed["evidence_errors"])
        self.assertIn("observability Helm evidence checksum or chart inputs differ", observed["evidence_errors"])

    def test_observability_scan_must_bind_exact_rendered_images(self):
        self.obs_render.write_text(self.obs_render.read_text().replace("grafana:lock-", "grafana:other-"))
        self.bind_observability_render()
        self.assert_exit(2, "grafana rendered Deployment differs")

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

    def test_candidate_and_released_require_thirteen_images(self):
        self.assertEqual(len(self.assert_exit(0)["image_locks"]), 13)
        candidate = self.evaluate(candidate_metrics_lock=self.metrics_lock)
        self.assertEqual(candidate["evaluation_scope"], "pre-promotion")
        self.assertEqual(gate_exit(candidate), 0, candidate)
        del self.status["image-prometheus"]
        self.assert_exit(2, "image-prometheus required scan is missing")
        self.assertEqual(gate_exit(self.evaluate(candidate_metrics_lock=self.metrics_lock)), 2)

    def test_missing_metrics_assessment(self):
        (self.evidence / "metrics-assessment.json").unlink()
        self.assert_exit(2, "metrics assessment evidence is missing")

    def test_metrics_wrong_identity_with_current_checksums(self):
        report = read_json(self.evidence / "image-prometheus.json")
        report["Metadata"]["ImageID"] = IMAGE
        self.save("image-prometheus", report)
        self.bind_metrics()
        self.assert_exit(2, "Scanner image identity mismatch")

    def test_altered_metrics_report(self):
        path = self.evidence / "image-prometheus.json"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assert_exit(2, "metrics assessment checksum")

    def test_altered_metrics_binary_inventory(self):
        data = read_json(self.metrics_coverage)
        data["prometheus"]["files"]["bin/promtool"]["sha256"] = IMAGE
        write_json(self.metrics_coverage, data)
        self.bind_metrics()
        self.assert_exit(2, "original binary checksum differs")

    def test_unexpected_metrics_native_file(self):
        data = read_json(self.metrics_coverage)
        data["prometheus"]["files"]["bin/native"] = data["prometheus"]["files"]["bin/promtool"].copy()
        write_json(self.metrics_coverage, data)
        self.bind_metrics()
        self.assert_exit(2, "Filesystem provenance mismatch")

    def test_missing_metrics_executable_coverage(self):
        report = read_json(self.evidence / "image-prometheus.json")
        report["Results"].pop()
        self.save("image-prometheus", report)
        self.bind_metrics()
        self.assert_exit(2, "Incomplete Go binary coverage")

    def test_missing_metrics_config_scan(self):
        del self.status["config-metrics-helm"]
        self.assert_exit(2, "config-metrics-helm required scan is missing")

    def test_wrong_rendered_metrics_image_with_current_checksums(self):
        self.metrics_render.write_text(self.metrics_render.read_text().replace(
            "docker.io/connectbridge-local/prometheus:lock-", "docker.io/unrelated/prometheus:lock-"))
        self.bind_metrics()
        self.assert_exit(2, "rendered Deployment differs")

    def test_metrics_gate_rejects_altered_rule_wiring_with_current_checksums(self):
        original = self.metrics_render.read_text()
        cases = (
            ("tampered rule bytes", lambda config, pod: config.update({"alerts.yaml": "groups: []"}),
             "alert rules differ"),
            ("redirected rule file", lambda config, pod: config.update(
                {"prometheus.yml": config["prometheus.yml"].replace("/alerts.yaml", "/unreviewed.yaml")}),
             "reviewed local alert rule file"),
            ("unbound checksum", lambda config, pod: pod["metadata"]["annotations"].update({"checksum/config": "old"}),
             "rollout checksum"),
            ("incorrect ConfigMap", lambda config, pod: pod["spec"]["volumes"][0]["configMap"].update(name="elsewhere"),
             "configuration volume"),
            ("writable rule mount", lambda config, pod: pod["spec"]["containers"][0]["volumeMounts"][0].update(readOnly=False),
             "read-only configuration mount"),
            ("unsafe endpoint", lambda config, pod: pod["spec"]["containers"][0]["args"].append("--web.enable-lifecycle"),
             "flags differ"),
        )
        for condition, alter, message in cases:
            with self.subTest(condition=condition):
                resources = list(yaml.safe_load_all(original))
                config, = [r["data"] for r in resources if r["kind"] == "ConfigMap"]
                pod, = [r["spec"]["template"] for r in resources if r["metadata"]["name"] == "prometheus"]
                alter(config, pod)
                self.metrics_render.write_text(yaml.safe_dump_all(resources))
                self.bind_metrics()
                self.assert_exit(2, message)

    def test_critical_high_unknown_metrics_are_blocking(self):
        for severity in ("CRITICAL", "HIGH", "UNKNOWN"):
            with self.subTest(severity=severity):
                self.update("image-prometheus", "Vulnerabilities", dict(VULN, Severity=severity))
                self.bind_metrics()
                self.assert_exit(1, f"image-prometheus {severity}")

    def test_metrics_secret_is_blocking(self):
        self.update("image-postgres-exporter", "Secrets", dict(RuleID="github-pat", Severity="HIGH"))
        self.bind_metrics()
        self.assert_exit(1, "image-postgres-exporter secret finding")

    def test_metrics_database_intelligence_stale(self):
        metadata = read_json(self.evidence / "databases.json")
        metadata["db"]["UpdatedAt"] = (NOW - timedelta(hours=49)).isoformat()
        write_json(self.evidence / "databases.json", metadata)
        self.bind_metrics_assessment()
        self.assert_exit(2, "db vulnerability intelligence is stale")

    def test_metrics_failed_scan_execution(self):
        self.status["image-postgres-exporter"]["status"] = "failed"
        self.assert_exit(2, "image-postgres-exporter scanner execution failed")

    def test_released_business_report_must_match_scanned_render(self):
        with (self.business_render / "app.yaml").open("a") as stream:
            stream.write("# Modified after scanning\n")
        self.assert_exit(2, "released business Helm evidence checksum")

    def test_released_business_render_rejects_unlocked_workload(self):
        app = self.business_render / "app.yaml"
        app.write_text(app.read_text().replace("docker.io/connectbridge-local/crm:lock-", "other.invalid/crm:"))
        self.bind_business_render()
        self.assert_exit(2, "released crm workload image differs")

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
        rendered = self.business_render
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
