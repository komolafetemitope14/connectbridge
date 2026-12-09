"""Fail-closed validation of minimal metrics image evidence."""

import hashlib
import json
import re
from pathlib import Path


EXPECTED = {
    "prometheus": {
        "bin/prometheus",
        "bin/promtool",
    },
    "postgres-exporter": {
        "bin/postgres_exporter",
    },
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return (
        isinstance(value, str)
        and re.fullmatch(
            r"sha256:[0-9a-f]{64}", value
        ) is not None
    )


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(
            stream, "sha256"
        ).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text())


def validate_component(
    name, lock, provenance, report,
    inventory, identities, *, enforce_findings=True
):
    require(name in EXPECTED, "Unexpected metrics component")

    expected = EXPECTED[name]

    source = lock["source"]
    manifest = lock["manifest"]
    config = provenance["config"]

    require(
        isinstance(source, str)
        and "@" in source
        and digest(source.rsplit("@", 1)[1]),
        "Invalid immutable source"
    )

    require(digest(manifest), "Invalid platform manifest")
    require(digest(config), "Invalid configuration digest")

    require(
        provenance["source"] == source
        and provenance["manifest"] == manifest,
        "Provenance lock mismatch"
    )

    require(
        provenance["platform"] == "linux/amd64"
        and provenance["runtime_user"] == "65534:65534",
        "Unexpected runtime platform or user"
    )

    require(
        provenance["platform_descriptor"]["digest"]
        == manifest,
        "Platform descriptor mismatch"
    )

    require(
        inventory["config"] == config
        and identities["config"] == config,
        "Configuration identity mismatch"
    )

    require(
        source in identities["repository_digests"],
        "Source missing from verified identities"
    )

    require(
        inventory == provenance["filesystem_inventory"],
        "Filesystem provenance mismatch"
    )

    require(
        inventory["packaged_links"] == 0,
        "Unexpected packaged filesystem links"
    )

    require(
        set(inventory["executables"]) == expected,
        "Executable allowlist mismatch"
    )

    files = inventory["files"]
    discovered = set()

    for path, record in files.items():
        require(
            not path.startswith("/")
            and ".." not in path.split("/"),
            "Unsafe filesystem path"
        )

        require(
            digest(record["sha256"]),
            "Invalid filesystem digest"
        )

        require(
            isinstance(record["size"], int)
            and record["size"] >= 0,
            "Invalid filesystem size"
        )

        if record["elf"] or int(record["mode"], 8) & 0o111:
            discovered.add(path)

    require(
        discovered == expected,
        "Unaccounted executable or ELF component"
    )

    require(
        all(files[path]["elf"] for path in expected),
        "Expected Go executable missing ELF identity"
    )

    require(
        report["SchemaVersion"] == 2
        and report["ArtifactType"] == "container_image",
        "Unexpected scan report format"
    )

    require(
        report["ArtifactName"] in {
            source, identities["reference"]
        },
        "Unexpected scanner artifact"
    )

    metadata = report["Metadata"]

    require(
        source in metadata.get("RepoDigests", []),
        "Scanner repository identity mismatch"
    )

    require(
        metadata["ImageID"] in {
            source.rsplit("@", 1)[1],
            manifest,
            config
        },
        "Scanner image identity mismatch"
    )

    require(
        metadata["DiffIDs"]
        == identities["diff_ids"]
        == provenance["diff_ids"]
        and bool(metadata["DiffIDs"]),
        "Scanner filesystem layer mismatch"
    )

    targets = set()
    packages = {}

    require(
        isinstance(report["Results"], list)
        and bool(report["Results"]),
        "Missing scanner results"
    )

    for result in report["Results"]:
        require(
            not enforce_findings or not result.get("Secrets"),
            "Detected secret"
        )

        for finding in result.get("Vulnerabilities") or []:
            severity = finding.get(
                "Severity", "UNKNOWN"
            ).upper()

            require(
                not enforce_findings or severity in {"LOW", "MEDIUM"},
                "Blocking metrics vulnerability: "
                + str(finding.get("VulnerabilityID"))
            )

        if result.get("Type") != "gobinary":
            continue

        target = result["Target"].lstrip("/")

        require(
            target not in targets,
            "Duplicate Go scan target"
        )

        require(
            isinstance(result.get("Packages"), list)
            and bool(result["Packages"]),
            "Missing Go package inventory"
        )

        targets.add(target)
        packages[target] = len(result["Packages"])

    require(
        targets == expected,
        "Incomplete Go binary coverage"
    )

    require(
        packages == identities["package_counts"],
        "Go package inventory count mismatch"
    )

    return {
        "source": source,
        "manifest": manifest,
        "config": config,
        "go_targets": sorted(targets),
        "package_counts": packages,
    }


def validate_bundle(
    lock_path, provenance_path,
    inventory_path, identities_path
):
    locks = read_json(lock_path)
    provenance = read_json(provenance_path)
    inventory = read_json(inventory_path)
    identities = read_json(identities_path)

    require(
        set(locks)
        == set(provenance)
        == set(inventory)
        == set(identities)
        == set(EXPECTED),
        "Incomplete metrics evidence inventory"
    )

    results = {}

    for name in sorted(EXPECTED):
        record = provenance[name]
        identity = identities[name]

        report_path = Path(record["report"])
        recipe = Path(record["dockerfile"])

        require(
            sha256(report_path)
            == record["report_sha256"]
            == identity["report_sha256"],
            "Scan report checksum mismatch"
        )

        require(
            sha256(inventory_path)
            == identity["filesystem_inventory_sha256"],
            "Filesystem inventory checksum mismatch"
        )

        require(
            sha256(recipe) == record["dockerfile_sha256"],
            "Packaging recipe checksum mismatch"
        )

        results[name] = validate_component(
            name,
            locks[name],
            record,
            read_json(report_path),
            inventory[name],
            identity
        )

    return results
