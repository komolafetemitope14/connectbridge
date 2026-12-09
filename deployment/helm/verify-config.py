#!/usr/bin/env python3
"""Check shared configuration, image locks and Secret wiring across all rendered profiles."""
import argparse
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import yaml

HERE = Path(__file__).resolve().parent
CHART = HERE / "connectbridge"
ROOT = HERE.parents[1]
TOPOLOGY = yaml.safe_load((CHART / "files/topology.yaml").read_text())
NAMESPACES = {name: f"connectbridge-{profile}"
              for profile, names in TOPOLOGY["profiles"].items() for name in names}


def synthetic_secrets():
    spec = importlib.util.spec_from_file_location("phase11_secrets", HERE / "provision-secrets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {(item["metadata"]["namespace"], item["metadata"]["name"]):
            {key: base64.b64decode(value).decode() for key, value in item["data"].items()}
            for item in module.build_bundle(synthetic=True)["objects"]}


def render():
    documents = []
    for profile in TOPOLOGY["profiles"]:
        ns = f"connectbridge-{profile}"
        rendered = subprocess.check_output(["helm", "template", ns, str(CHART), "--namespace", ns,
                                            "--set", f"profile={profile}",
                                            "--kube-version", "1.37.0"], text=True)
        documents.extend(doc for doc in yaml.safe_load_all(rendered) if doc)
    objects = {(doc["kind"], doc["metadata"]["namespace"], doc["metadata"]["name"]): doc
               for doc in documents}
    assert len(objects) == len(documents), "duplicate object identity"
    assert not any(doc["kind"] == "Secret" for doc in documents), "rendered a Secret"
    return objects


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-baseline", type=Path, help="released image lock used by the local Compose baseline")
    args = parser.parse_args()
    objects = render()
    private = synthetic_secrets()
    images = json.loads((CHART / "files/images.json").read_text())
    phase9 = (ROOT / "deployment/docker/phase9-images.env").read_text()
    phase10 = (ROOT / "deployment/docker/compose.phase10.yaml").read_text()
    phase12 = ROOT / "deployment/docker/phase12-images.env"
    if phase12.exists():
        compose_keys = {"postgresql": "CB_PHASE9_POSTGRES_IMAGE", "rabbitmq": "CB_PHASE9_RABBIT_IMAGE",
                        "keycloak": "CB_KEYCLOAK_IMAGE", "kong": "CB_PHASE10_KONG_IMAGE",
                        **{name: f"CB_PHASE9_{name.upper()}_IMAGE" for name in ("crm", "inventory", "billing", "middleware")}}
        compose = dict(line.split("=", 1) for line in phase12.read_text().splitlines()
                       if line and not line.startswith("#"))
        if args.compose_baseline:
            compose_images = json.loads(args.compose_baseline.read_text())
        else:
            compose_images = json.loads((HERE / "image-provenance.json").read_text())["images"]
        assert compose == {key: compose_images[name]["source"] for name, key in compose_keys.items()}
    else:
        for name, image in images.items():
            assert image["source"] in (phase10 if name == "kong" else phase9), name

    memory = {"requests": 0, "limits": 0}
    for name, ns in NAMESPACES.items():
        release = objects["Deployment", ns, name]["spec"]
        spec = release["template"]["spec"]
        container, = spec["containers"]
        assert release["replicas"] == 1 and release["strategy"] == {"type": "Recreate"}, name
        assert spec["automountServiceAccountToken"] is False, name
        assert spec["securityContext"]["runAsNonRoot"] is True, name
        assert spec["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault", name
        policy = objects["NetworkPolicy", ns, name]["spec"]
        assert set(policy["policyTypes"]) == {"Ingress", "Egress"}, name
        svc = objects["Service", ns, name]["spec"]
        service_port, = svc["ports"]
        assert svc["type"] == "ClusterIP" and "nodePort" not in service_port, name
        assert container["ports"] == [{"name": "service", "containerPort": service_port["port"]}], name
        for resource in memory:
            memory[resource] += int(container["resources"][resource]["memory"].removesuffix("Mi"))
        for pod_container in spec.get("initContainers", []) + [container]:
            image_name = "postgresql" if name == "identity-db" else name
            tag = images[image_name]["source"].split(":")[-1]
            assert pod_container["image"] == f"docker.io/connectbridge-local/{image_name}:lock-{tag}", name
            assert pod_container["imagePullPolicy"] == "Never", name
            assert pod_container["securityContext"]["capabilities"]["drop"] == ["ALL"], name
        assert all(probe in container for probe in ("startupProbe", "readinessProbe", "livenessProbe")), name
        for env in container.get("env", []):
            if "valueFrom" in env:
                ref = env["valueFrom"]["secretKeyRef"]
                assert ref["key"] in private[ns, ref["name"]], name
        if (ns, f"{name}-credentials") in private:
            actual = {entry["valueFrom"]["secretKeyRef"]["key"] for entry in container["env"]}
            assert actual == private[ns, f"{name}-credentials"].keys(), name
        for volume in spec["volumes"]:
            if "secret" in volume:
                assert (ns, volume["secret"]["secretName"]) in private, name
            if "persistentVolumeClaim" in volume:
                claim = objects["PersistentVolumeClaim", ns, volume["persistentVolumeClaim"]["claimName"]]
                assert claim["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep", name

    def config(name):
        return objects["ConfigMap", NAMESPACES[name], name]["data"]

    identity = config("keycloak")
    assert identity["KC_HOSTNAME_BACKCHANNEL_DYNAMIC"] == "true"
    backstage = "http://keycloak.connectbridge-identity.svc.cluster.local:8080/realms/connectbridge"
    app = "connectbridge-app"
    app_db = private["connectbridge-data", "postgresql-credentials"]
    for name in TOPOLOGY["profiles"]["app"]:
        env = config(name)
        assert env["CONNECTBRIDGE_OIDC_ISSUER"] == identity["KC_HOSTNAME"] + "/realms/connectbridge"
        assert env["CONNECTBRIDGE_OIDC_JWKS_HTTP_URL"] == backstage + "/protocol/openid-connect/certs"
        assert f"/cb_{name}?connectTimeout=2&socketTimeout=5" in env["CB_DB_URL"]
        credentials = private[app, f"{name}-credentials"]
        assert credentials["CB_DB_PASSWORD"] == app_db[f"CB_{name.upper()}_APP_PASSWORD"]
        assert credentials["CB_MIGRATION_PASSWORD"] == app_db[f"CB_{name.upper()}_MIGRATION_PASSWORD"]

    middleware = private[app, "middleware-credentials"]
    realm = json.loads(private[NAMESPACES["keycloak"], "keycloak-realm"]["connectbridge-realm.json"])
    for name in ("crm", "inventory"):
        client, = [entry for entry in realm["clients"] if entry["clientId"] == f"middleware-{name}"]
        assert client["secret"] == middleware[f"CONNECTBRIDGE_{name.upper()}_CLIENT_SECRET"]
        assert client["serviceAccountsEnabled"] and not client["directAccessGrantsEnabled"]
    assert config("middleware")["CONNECTBRIDGE_OIDC_TOKEN_HTTP_URL"] == backstage + "/protocol/openid-connect/token"
    assert private[NAMESPACES["keycloak"], "keycloak-credentials"]["KC_DB_PASSWORD"] == (
        private[NAMESPACES["identity-db"], "identity-db-credentials"]["KEYCLOAK_DB_PASSWORD"]
    )

    definitions = json.loads(private[NAMESPACES["rabbitmq"], "rabbitmq-definitions"]["connectbridge-definitions.json"])
    rabbit = {"billing": private[app, "billing-credentials"]["CB_RABBIT_PASSWORD"],
              "middleware": middleware["CB_RABBIT_PASSWORD"],
              "operator": middleware["CONNECTBRIDGE_REPLAY_BROKER_PASSWORD"]}
    for user in definitions["users"]:
        decoded = base64.b64decode(user["password_hash"])
        salt, digest = decoded[:4], decoded[4:]
        assert digest == hashlib.sha256(salt + rabbit[user["name"]].encode()).digest()

    gateway = objects["ConfigMap", NAMESPACES["kong"], "kong-files"]["data"]["connectbridge.yaml"]
    canonical = (ROOT / "gateway/kong/kong.yaml").read_text()
    assert gateway.strip() == canonical.replace("http://middleware:8080",
                                                  "http://middleware.connectbridge-app.svc.cluster.local:8080").strip()
    assert all(config("kong")[key] == "off" for key in ("KONG_ADMIN_LISTEN", "KONG_ADMIN_GUI_LISTEN",
                                                       "KONG_CLUSTER_LISTEN", "KONG_STREAM_LISTEN"))
    print(f"{len(objects)} public resources across five releases and {len(private)} synthetic Secrets checked.")
    print(f"Steady-state application memory requests {memory['requests']}Mi, limits {memory['limits']}Mi.")


if __name__ == "__main__":
    main()
