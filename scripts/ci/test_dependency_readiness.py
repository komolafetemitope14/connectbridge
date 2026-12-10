"""Regression tests for the CI dependency checker."""

from pathlib import Path
import socket
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).with_name(
    "wait-for-dependency.py"
)


class DependencyReadinessTests(unittest.TestCase):

    def run_check(self, host, port, timeout=1):
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--host", host,
                "--port", str(port),
                "--timeout", str(timeout),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_reachable_dependency(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]

            result = self.run_check("127.0.0.1", port)

            self.assertEqual(result.returncode, 0)
            self.assertIn("TCP reachable", result.stdout)

    def test_unavailable_dependency(self):
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            port = reserved.getsockname()[1]

            result = self.run_check("127.0.0.1", port)

            self.assertEqual(result.returncode, 1)
            self.assertIn("unavailable", result.stderr)

    def test_invalid_port(self):
        result = self.run_check("127.0.0.1", 65536)
        self.assertEqual(result.returncode, 2)

    def test_invalid_timeout(self):
        result = self.run_check("127.0.0.1", 5432, 0)
        self.assertEqual(result.returncode, 2)

    def test_non_loopback_rejected(self):
        result = self.run_check("192.0.2.1", 5432)
        self.assertEqual(result.returncode, 2)
        self.assertIn("loopback", result.stderr)


if __name__ == "__main__":
    unittest.main()
