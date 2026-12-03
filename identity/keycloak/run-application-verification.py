#!/usr/bin/env python3
"""Run bounded packaged JARs against the already-started local Phase 9B dependencies."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

from provision import PRIVATE, ROOT


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=24)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def launch():
    os.chdir(ROOT)
    identities = json.loads((PRIVATE / "test-identities.json").read_text())
    env = {**os.environ, "CB_MESSAGING_ENABLED": "true"}
    operator_password = env.pop("CB_RABBIT_OPERATOR_PASSWORD")
    java = Path(env.get("JAVA_HOME", "/usr/lib/jvm/java-21-openjdk-amd64")) / "bin/java"
    processes = []
    with ExitStack() as stack:
        for port, app in enumerate(("crm", "inventory", "billing", "middleware"), 8081):
            jar = Path(f"services/{app}/target/connectbridge-{app}-0.1.0-SNAPSHOT.jar")
            app_env = dict(env)
            if app == "middleware":
                app_env.update(
                    CONNECTBRIDGE_CRM_CLIENT_SECRET=identities["services"]["middleware-crm"],
                    CONNECTBRIDGE_INVENTORY_CLIENT_SECRET=identities["services"]["middleware-inventory"],
                    CONNECTBRIDGE_REPLAY_BROKER_PASSWORD=operator_password,
                    CONNECTBRIDGE_REPLAY_AUDIT_PATH=str(PRIVATE / "phase9b-replay-audit.ndjson"),
                )
            with Path(f"logs/phase-9b-{app}.log").open("w") as log:
                process = subprocess.Popen([str(java), "-Xms48m", "-Xmx192m", "-XX:ActiveProcessorCount=2",
                                            "-jar", str(jar)], stdout=log, stderr=subprocess.STDOUT, env=app_env)
            stack.callback(stop, process)
            processes.append(process)
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError(f"{app} stopped before becoming ready")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/actuator/health/readiness", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError(f"{app} readiness timed out")
            print(f"PASS {app} packaged JAR ready", flush=True)
        subprocess.run([sys.executable, "identity/keycloak/verify-applications.py", *sys.argv[1:]], check=True)
        subprocess.run(["ps", "-o", "pid,rss,pcpu", "-p", ",".join(str(p.pid) for p in processes)], check=True)


if __name__ == "__main__":
    launch()
