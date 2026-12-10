#!/usr/bin/env python3
"""Bounded TCP readiness checks for isolated CI dependencies."""

import argparse
import socket
import sys
import time


def wait_for_dependency(host, port, timeout):
    started = time.monotonic()
    deadline = started + timeout

    while True:
        remaining = deadline - time.monotonic()

        if remaining <= 0:
            print(
                f"FAIL: {host}:{port} unavailable "
                f"after {timeout:g} seconds.",
                file=sys.stderr,
            )
            return 1

        try:
            with socket.create_connection(
                (host, port),
                timeout=min(2.0, remaining),
            ):
                elapsed = time.monotonic() - started
                print(
                    f"PASS: {host}:{port} TCP reachable "
                    f"after {elapsed:.2f} seconds."
                )
                return 0

        except OSError:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(1.0, remaining))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    if args.host not in ("127.0.0.1", "::1"):
        parser.error("Only loopback CI dependencies are supported.")

    if not 1 <= args.port <= 65535:
        parser.error("Invalid TCP port.")

    if not 1 <= args.timeout <= 300:
        parser.error("Timeout must be between 1 and 300 seconds.")

    return wait_for_dependency(
        args.host,
        args.port,
        args.timeout,
    )


if __name__ == "__main__":
    sys.exit(main())
