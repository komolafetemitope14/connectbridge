"""Explicit validation and text projection of approved documentation assets."""

import hashlib
import re
import struct
import zlib

APPROVED = {
    'docs/images/architecture.png': '0053ba712c9203aae84ddd1c6388a5aeaf8d09a28dcc430c8ba15fdd3168148f',
    'docs/images/ci-pipeline.png': '0c03ee1a921245e064d65e0c19e171b4785ca2bcc77116c1be67d26e0d737c7b',
    'docs/images/screenshots/grafana.png': 'c7ffaf8e2cb1a1c6e734f1873b392855124e0abaf7af1ff249c1e7c0980d2ff5',
    'docs/images/screenshots/keycloak.png': '1a6a4582c14ff13a162d308f371ac83ea9f5fa71df7ac2e7dc9c23f22fecc590',
    'docs/images/screenshots/prometheus.png': 'a2cc2c2b5d0a9d73ec882d2ebda2c4c4083856158fb15ab57fbe06acbaf8a134',
    'docs/images/screenshots/rabbitmq.png': 'eef39b825f91fb85f88ebf1348d35ce2b3525bba7ca101ba80c2bf2aaec82b83',
}

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png(raw):
    if not raw.startswith(SIGNATURE):
        raise ValueError("Invalid PNG signature")

    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("PNG exceeds permitted size")

    position = 8
    chunks = []
    ended = False

    while position < len(raw):
        if position + 12 > len(raw):
            raise ValueError("Truncated PNG chunk")

        size = struct.unpack_from(">I", raw, position)[0]
        kind = raw[position + 4:position + 8]
        end = position + 12 + size

        if end > len(raw):
            raise ValueError("Invalid PNG chunk length")

        data = raw[position + 8:position + 8 + size]
        crc = struct.unpack_from(">I", raw, end - 4)[0]

        if zlib.crc32(kind + data) & 0xffffffff != crc:
            raise ValueError("PNG checksum mismatch")

        chunks.append(kind)

        if len(chunks) == 1:
            if kind != b"IHDR" or size != 13:
                raise ValueError("Invalid PNG header")

            width, height = struct.unpack_from(">II", data)

            if not (0 < width <= 8192 and 0 < height <= 8192):
                raise ValueError("Invalid PNG dimensions")

        if kind == b"IEND":
            if size != 0 or end != len(raw):
                raise ValueError("Invalid PNG termination")

            ended = True
            break

        position = end

    if not ended or b"IDAT" not in chunks:
        raise ValueError("Incomplete PNG")

    if chunks.count(b"IHDR") != 1:
        raise ValueError("Duplicate PNG header")


def source_bytes(path, raw):
    name = str(path)

    if name not in APPROVED:
        return raw

    validate_png(raw)

    digest = hashlib.sha256(raw).hexdigest()

    if digest != APPROVED[name]:
        raise ValueError(
            f"Unapproved documentation binary: {name}"
        )

    strings = re.findall(rb"[\x20-\x7e]{4,}", raw)

    return (
        b"# Approved documentation PNG\n"
        + b"# SHA256: "
        + digest.encode()
        + b"\n"
        + b"\n".join(strings)
        + b"\n"
    )


def binary_record(path, raw):
    if str(path) not in APPROVED:
        return None

    projected = source_bytes(path, raw)

    return {
        "format": "PNG",
        "method": "pinned-binary-printable-text-v1",
        "original_sha256": hashlib.sha256(raw).hexdigest(),
        "projection_sha256": hashlib.sha256(projected).hexdigest(),
    }
