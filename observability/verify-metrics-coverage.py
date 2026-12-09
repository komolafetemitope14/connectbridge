#!/usr/bin/env python3
"""Inventory the actual OCI layers of the locked scratch metrics images."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import tempfile

PACKAGE_DIRS = (
    "lib/apk/db", "var/lib/dpkg", "var/lib/rpm", "usr/lib/sysimage/rpm",
    "var/lib/pacman",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def blob(archive, descriptor):
    digest = descriptor["digest"]
    member = archive.getmember("blobs/sha256/" + digest.removeprefix("sha256:"))
    require(member.isfile() and member.size == descriptor["size"], "Invalid OCI blob size")
    with archive.extractfile(member) as stream:
        require("sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                "OCI blob checksum mismatch")
    return member


def collect_files(archive, descriptor, diff_id, files):
    member = blob(archive, descriptor)
    media_type = descriptor["mediaType"]
    require(media_type in {"application/vnd.oci.image.layer.v1.tar+gzip",
                           "application/vnd.oci.image.layer.v1.tar"}, "Unexpected OCI layer format")
    with archive.extractfile(member) as raw:
        with gzip.GzipFile(fileobj=raw) if media_type.endswith("+gzip") else raw as stream:
            require("sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == diff_id,
                    "Uncompressed layer checksum differs from image configuration")
    with archive.extractfile(member) as raw, tarfile.open(fileobj=raw, mode="r|*") as layer:
        for item in layer:
            path = item.name.removeprefix("./").rstrip("/")
            if item.isdir() and path in {"", "."}:
                continue
            parts = PurePosixPath(path).parts
            require(parts and not path.startswith("/") and ".." not in parts
                    and not any(part.startswith(".wh.") for part in parts),
                    "Unexpected OCI layer path or whiteout")
            require(path not in {"etc/os-release", "usr/lib/os-release"}
                    and not any(path == base or path.startswith(base + "/") for base in PACKAGE_DIRS),
                    "Scratch image contains OS package metadata")
            if item.isdir():
                continue
            require(item.isfile() and path not in files, "Unexpected duplicate, link or special file")
            with layer.extractfile(item) as stream:
                magic = stream.read(4)
                digest = hashlib.sha256(magic)
                for data in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(data)
            files[path] = dict(sha256="sha256:" + digest.hexdigest(), size=item.size,
                               elf=magic == b"\x7fELF", mode=oct(item.mode))


def inspect_image(lock, output):
    source = lock["source"]
    metadata, = json.loads(subprocess.check_output(
        ["docker", "image", "inspect", "--platform", "linux/amd64", source], timeout=30))
    require(source in metadata.get("RepoDigests", []) and metadata["Descriptor"]["digest"] == lock["manifest"],
            "Docker source or platform descriptor differs from the lock")

    with tempfile.TemporaryDirectory(dir=output) as work:
        path = Path(work) / "image.tar"
        subprocess.run(["docker", "image", "save", "--platform", "linux/amd64", "-o", path, source],
                       check=True, timeout=180)
        with tarfile.open(path) as archive:
            index = json.load(archive.extractfile("index.json"))
            descriptor, = [item for item in index["manifests"] if item["digest"] == lock["manifest"]]
            manifest = json.load(archive.extractfile(blob(archive, descriptor)))
            config = manifest["config"]["digest"]
            content = json.load(archive.extractfile(blob(archive, manifest["config"])))
            require((content["os"], content["architecture"], content["config"]["User"])
                    == ("linux", "amd64", "65534:65534"), "Unexpected OCI image platform or user")
            require(metadata["RootFS"]["Layers"] == content["rootfs"]["diff_ids"],
                    "Docker and OCI layer identities differ")
            files = {}
            for layer, diff_id in zip(manifest["layers"], content["rootfs"]["diff_ids"], strict=True):
                collect_files(archive, layer, diff_id, files)

    executables = sorted(path for path, item in files.items() if item["elf"] or int(item["mode"], 8) & 0o111)
    return dict(config=config, executables=executables, files=files, packaged_links=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    locks = json.loads(args.lock.read_text())
    require(set(locks) == {"prometheus", "postgres-exporter"}, "Unexpected metrics lock inventory")
    result = {name: inspect_image(lock, args.output.parent) for name, lock in sorted(locks.items())}
    with args.output.open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
