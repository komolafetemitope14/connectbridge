#!/usr/bin/env python3
"""Use synthetic bootstrap data in isolated disposable containers to validate candidates."""
import argparse
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import yaml

from assess import Assessment, CHART, HELM, ROOT, read_json, run, write_json
from candidates import APPS, EVIDENCE

HTTP = """exec 3<>/dev/tcp/127.0.0.1/$1
printf 'GET %s HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' "$2" >&3
read -r protocol status remainder <&3
printf '%s' "$status"
"""


def config():
    source = importlib.util.spec_from_file_location("phase11_verify", HELM / "verify-config.py")
    module = importlib.util.module_from_spec(source)
    source.loader.exec_module(module)
    return module.render(), module.synthetic_secrets()


def wait(command, ready, timeout=145):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        check = subprocess.run(command, capture_output=True, timeout=12)
        if check.returncode == 0 and ready(check.stdout):
            return
        time.sleep(2)
    raise RuntimeError("Candidate readiness timed out")


def bind(host, target):
    return ["--mount", f"type=bind,source={host},target={target},readonly"]


def tmpfs(path, uid, gid, size="32m"):
    return ["--tmpfs", f"{path}:rw,nosuid,nodev,uid={uid},gid={gid},mode=0700,size={size}"]


def file(work, name, text):
    path = work / name
    path.write_text(text)
    path.chmod(0o444)
    return path


def env_file(work, name, values):
    path = work / f"{name}.env"
    path.write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    return ["--env-file", str(path)]


class Smoke:
    def __init__(self, output, candidates, requested):
        self.output = output
        self.candidates = candidates
        self.requested = requested
        self.resources = Assessment(output)
        self.objects, self.secrets = config()
        self.lock = read_json(CHART / "files/images.json")
        self.prefix = f"connectbridge-phase12-b-{os.getpid()}"

    def reference(self, name):
        return read_json(self.candidates / f"provenance-{name}.json")["digest_reference"]

    @contextmanager
    def container(self, name, image, options, *cmd):
        self.resources.checkpoint(f"start-{name}")
        label = f"{self.prefix}-{name}"
        cid = run("docker", "run", "--detach", "--rm", "--pull=never", "--name", label,
                  "--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only",
                  *options, image, *cmd).decode().strip()
        try:
            yield cid
            (self.output / f"stats-{name}.txt").write_bytes(run("docker", "stats", "--no-stream", "--format",
                                                               "{{.MemUsage}} {{.CPUPerc}}", cid))
        finally:
            with (self.output / f"container-{name}.log").open("wb") as log:
                subprocess.run(["docker", "logs", cid], stdout=log, stderr=log, timeout=15, check=False)
            subprocess.run(["docker", "stop", "--time", "12", cid],
                           capture_output=True, timeout=30, check=False)
            self.resources.checkpoint(f"stop-{name}")

    def public(self, profile, name):
        return self.objects["ConfigMap", f"connectbridge-{profile}", name]["data"]

    @staticmethod
    def http(cid, port, path):
        return ["docker", "exec", cid, "bash", "-ec", HTTP, "_", str(port), path]

    @contextmanager
    def database(self, work, identity=False):
        name, profile = ("identity-db", "identity") if identity else ("postgresql", "data")
        credentials = self.secrets[f"connectbridge-{profile}", f"{name}-credentials"]
        env = {**self.public(profile, name), **credentials}
        hook = ROOT / ("identity/keycloak/init-db.sh" if identity else "database/postgresql/10-connectbridge.sh")
        opts = ["--network", "none", "--memory", "256m", "--cpus", "1",
                *tmpfs("/var/lib/postgresql", 70, 70, "320m"), *tmpfs("/var/run/postgresql", 70, 70),
                *tmpfs("/tmp", 70, 70), *env_file(work, name, env),
                *bind(hook, "/docker-entrypoint-initdb.d/10-connectbridge.sh")]
        with self.container(name, self.lock["postgresql"]["source"], opts) as db:
            wait(["docker", "exec", db, "pg_isready", "-h", "127.0.0.1"], lambda _: True, 70)
            yield db

    def java(self, work):
        with self.database(work) as db:
            for name in APPS:
                if name not in self.requested:
                    continue
                reference = self.reference(name)
                sums = [run("docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
                            "--cap-drop=ALL", "--entrypoint", "sha256sum", ref, "/app/application.jar").split()[0]
                        for ref in (self.lock[name]["source"], reference)]
                if sums[0] != sums[1]:
                    raise RuntimeError(f"{name}: packaged Java bytes changed")
                values = {**self.public("app", name), **self.secrets["connectbridge-app", f"{name}-credentials"]}
                values["CB_DB_URL"] = values["CB_DB_URL"].replace("postgresql.connectbridge-data.svc.cluster.local", "127.0.0.1")
                values["CB_MESSAGING_ENABLED"] = "false"
                options = ["--network", f"container:{db}", "--memory", "512m", "--cpus", "1",
                           *tmpfs("/tmp", 10001, 10001), *env_file(work, name, values)]
                if name == "middleware":
                    options += tmpfs("/var/lib/connectbridge/audit", 10001, 10001)
                with self.container(name, reference, options) as cid:
                    wait(self.http(cid, 8080, "/actuator/health/readiness"), lambda s: s == b"200")
                    denied = {"crm": "/api/v1/customers/1", "inventory": "/api/v1/products/1",
                              "billing": "/api/v1/invoices/1", "middleware": "/api/v1/orders/1"}[name]
                    status = run(*self.http(cid, 8080, denied)).decode()
                    if status != "401":
                        raise RuntimeError(f"{name}: expected authentication rejection")
                self.record(name, {"jar_sha256": sums[0].decode(), "readiness": 200, "unauthenticated": 401})

    def rabbitmq(self, work):
        values = self.public("messaging", "rabbitmq")
        config = file(work, "rabbitmq.conf", self.public("messaging", "rabbitmq-files")["90-connectbridge.conf"])
        raw = self.secrets["connectbridge-messaging", "rabbitmq-definitions"]["connectbridge-definitions.json"]
        definitions = file(work, "definitions.json", raw)
        opts = ["--network", "none", "--hostname", "rabbitmq", "--memory", "512m", "--cpus", "1",
                *tmpfs("/var/lib/rabbitmq", 999, 999, "256m"), *tmpfs("/tmp", 999, 999),
                *env_file(work, "rabbitmq", values), *bind(config, "/etc/rabbitmq/conf.d/90-connectbridge.conf"),
                *bind(definitions, "/etc/rabbitmq/connectbridge-definitions.json")]
        with self.container("rabbitmq", self.reference("rabbitmq"), opts) as cid:
            wait(["docker", "exec", cid, "rabbitmq-diagnostics", "-q", "check_running"], lambda _: True)
            ctl = ["docker", "exec", cid, "rabbitmqctl"]
            queues = json.loads(run(*ctl, "-q", "list_queues", "-p", "/connectbridge", "name", "type", "durable",
                                    "arguments", "--formatter=json"))
            expected = json.loads(raw)
            assert {(q["name"], q["type"], q["durable"]) for q in queues} == {
                (q["name"], q["arguments"]["x-queue-type"], q["durable"]) for q in expected["queues"]}
            policies = json.loads(run(*ctl, "-q", "list_policies", "-p", "/connectbridge", "--formatter=json"))
            assert {q["name"] for q in policies} == {q["name"] for q in expected["policies"]}
            permissions = json.loads(run(*ctl, "-q", "list_permissions", "-p", "/connectbridge", "--formatter=json"))
            assert {tuple(p[k] for k in ("user", "configure", "write", "read")) for p in permissions} == {
                tuple(p[k] for k in ("user", "configure", "write", "read")) for p in expected["permissions"]}
            for user in ("billing", "middleware", "operator"):
                # These are the repository builder's deliberately synthetic fixtures.
                run(*ctl, "-q", "authenticate_user", user, f"fixture-rabbit-{user}")
            run("docker", "exec", cid, "rabbitmq-diagnostics", "-q", "check_local_alarms")
        self.record("rabbitmq", {"queues": len(queues), "policies": len(policies), "authenticated_roles": 3,
                                 "permission_tuples": len(permissions), "alarms": 0})

    def keycloak(self, work):
        with self.database(work, identity=True) as db:
            values = {**self.public("identity", "keycloak"), **self.secrets["connectbridge-identity", "keycloak-credentials"]}
            values["KC_DB_URL"] = "jdbc:postgresql://127.0.0.1:5432/cb_identity"
            realm = file(work, "connectbridge-realm.json",
                         self.secrets["connectbridge-identity", "keycloak-realm"]["connectbridge-realm.json"])
            opts = ["--network", f"container:{db}", "--memory", "1200m", "--cpus", "2", "--user", "1000:0",
                    *tmpfs("/tmp", 1000, 0), *tmpfs("/opt/keycloak/data/tmp", 1000, 0),
                    *env_file(work, "keycloak", values),
                    *bind(realm, "/opt/keycloak/data/import/connectbridge-realm.json")]
            with self.container("keycloak", self.reference("keycloak"), opts, "start", "--optimized", "--import-realm") as cid:
                wait(self.http(cid, 9000, "/health/ready"), lambda s: s == b"200")
                assert run(*self.http(cid, 8080, "/realms/connectbridge/.well-known/openid-configuration")) == b"200"
                assert run(*self.http(cid, 8080, "/realms/connectbridge/protocol/openid-connect/certs")) == b"200"
                assert run("docker", "exec", cid, "id", "-u").strip() == b"1000"
                assert run("docker", "inspect", "--format", "{{.HostConfig.ReadonlyRootfs}}", cid).strip() == b"true"
        self.record("keycloak", {"readiness": 200, "discovery": 200, "jwks": 200, "uid": 1000, "read_only": True})

    def kong(self, work):
        values = self.public("gateway", "kong")
        raw = self.public("gateway", "kong-files")["connectbridge.yaml"]
        config = file(work, "kong.yaml", raw)
        opts = ["--network", "none", "--memory", "384m", "--cpus", "1",
                *tmpfs("/tmp", 1000, 1000), *tmpfs("/kong-runtime", 1000, 1000, "64m"),
                *env_file(work, "kong", values), *bind(config, "/etc/kong/connectbridge.yaml")]
        image = self.reference("kong")
        parsed = run("docker", "run", "--rm", "--pull=never", "--read-only", "--cap-drop=ALL",
                     *opts, image, "kong", "config", "parse", values["KONG_DECLARATIVE_CONFIG"])
        assert b"parse successful" in parsed
        with self.container("kong", image, opts, "kong", "docker-start") as cid:
            wait(self.http(cid, 8100, "/status/ready"), lambda s: s == b"200")
            assert run(*self.http(cid, 8000, "/phase12-unmatched-route")) == b"404"
            for port in (8001, 8002, 8005):
                check = subprocess.run(self.http(cid, port, "/"), capture_output=True, timeout=10)
                assert check.returncode != 0
        self.record("kong", {"config_parsed": True, "readiness": 200, "unmatched": 404,
                             "disabled_listener_ports": [8001, 8002, 8005]})

    def record(self, name, data):
        write_json(self.output / f"{name}.json", data)
        print(f"{name}: candidate smoke passed", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--run-id", required=True)
    p.add_argument("names", nargs="*", choices=(*APPS, "keycloak", "rabbitmq", "kong"))
    args = p.parse_args()
    if not args.run_id.isalnum():
        p.error("use an alphanumeric smoke run ID")
    os.umask(0o077)
    output = EVIDENCE / f"smoke-{args.run_id}"
    output.mkdir()
    names = set(args.names) or {*APPS, "keycloak", "rabbitmq", "kong"}
    smoke = Smoke(output, args.evidence, names)
    failed = []
    for name in ("rabbitmq", "java", "kong", "keycloak"):
        if name not in names and not (name == "java" and names.intersection(APPS)):
            continue
        try:
            with tempfile.TemporaryDirectory(dir=output) as directory:
                getattr(smoke, name)(Path(directory))
        except (RuntimeError, KeyError, subprocess.SubprocessError, AssertionError) as error:
            failed.append(name)
            write_json(output / f"{name}-failure.json", {"type": type(error).__name__})
            print(f"{name}: candidate smoke failed ({type(error).__name__})", flush=True)
    if failed:
        raise SystemExit("Candidate smoke failures: " + ", ".join(failed))


if __name__ == "__main__":
    main()
