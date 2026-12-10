"""Helm source integrity and freshness verification."""

import hashlib
import json
import os
import sys

from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

CHARTS = (
    "deployment/helm/connectbridge",
    "deployment/helm/connectbridge-observability",
    "deployment/helm/connectbridge-metrics",
)

EXTRA = (
    "observability/metrics-values.yaml",
    "deployment/helm/verify-config.py",
    "scripts/ci/validate-helm.sh",
    "scripts/ci/helm_evidence.py",
)

PROFILES = (
    "app", "data", "identity", "gateway",
    "messaging", "observability", "metrics",
)

MAX_AGE = timedelta(hours=2)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    require(
        path.is_file() and not path.is_symlink(),
        f"Invalid regular file: {path}",
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_entry(root, path):
    if path.is_symlink():
        resolved = path.resolve(strict=True)

        require(
            resolved.is_relative_to(root),
            f"Link escapes repository: {path}",
        )

        require(
            resolved.is_file(),
            f"Invalid linked file: {path}",
        )

        return {
            "kind": "symlink",
            "link": os.readlink(path),
            "target": resolved.relative_to(root).as_posix(),
            "sha256": digest(resolved),
        }

    return {
        "kind": "file",
        "sha256": digest(path),
    }


def source_inventory(root):
    root = root.resolve()
    inventory = {}

    for name in CHARTS:
        chart = root / name

        require(
            chart.is_dir() and chart.resolve() == chart,
            f"Invalid chart: {chart}",
        )

        for path in sorted(chart.rglob("*")):
            if path.is_symlink() or path.is_file():
                key = path.relative_to(root).as_posix()
                inventory[key] = source_entry(root, path)

    for name in EXTRA:
        inventory[name] = source_entry(root, root / name)

    return inventory


def rendered_inventory(directory):
    expected = {
        f"connectbridge-{name}.yaml"
        for name in PROFILES
    }

    actual = {
        path.name
        for path in directory.glob("connectbridge-*.yaml")
    }

    require(actual == expected, "Helm render coverage differs")

    return {
        name: digest(directory / name)
        for name in sorted(expected)
    }


def unique_object(pairs):
    result = {}

    for key, value in pairs:
        require(key not in result, f"Duplicate key: {key}")
        result[key] = value

    return result


def read_json(path):
    digest(path)

    return json.loads(
        path.read_text(),
        object_pairs_hook=unique_object,
    )


def write_json(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def capture(root, directory):
    write_json(
        directory / "helm-sources-before.json",
        source_inventory(root),
    )


def finalize(root, directory):
    before = read_json(
        directory / "helm-sources-before.json"
    )

    require(
        before == source_inventory(root),
        "Helm sources changed during rendering",
    )

    write_json(
        directory / "helm-integrity.json",
        {
            "schema": 1,
            "completed_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "sources": before,
            "renders": rendered_inventory(directory),
        },
    )


def verify(root, directory, now):
    manifest = read_json(
        directory / "helm-integrity.json"
    )

    require(
        type(manifest["schema"]) is int
        and manifest["schema"] == 1,
        "Invalid Helm evidence schema",
    )

    completed = datetime.fromisoformat(
        manifest["completed_at"]
    )

    require(
        completed.tzinfo is not None,
        "Missing Helm timestamp timezone",
    )

    require(
        timedelta(0) <= now - completed <= MAX_AGE,
        "Helm evidence stale or future-dated",
    )

    require(
        manifest["sources"] == source_inventory(root),
        "Helm source integrity differs",
    )

    require(
        manifest["sources"] == read_json(
            directory / "helm-sources-before.json"
        ),
        "Initial Helm source inventory differs",
    )

    require(
        manifest["renders"] == rendered_inventory(directory),
        "Helm render integrity differs",
    )

    return manifest


if __name__ == "__main__":
    action = sys.argv[1]
    directory = Path(sys.argv[2]).resolve()

    if action == "capture":
        capture(ROOT, directory)
    elif action == "finalize":
        finalize(ROOT, directory)
    elif action == "verify":
        verify(ROOT, directory, datetime.now(timezone.utc))
    else:
        raise SystemExit("Unsupported action")

    print(f"PASS: Helm evidence {action}")
