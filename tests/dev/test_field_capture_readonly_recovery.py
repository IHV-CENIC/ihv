"""Protect public Scout standby routing without changing authenticated writer access."""

from pathlib import Path

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)

MANIFEST = Path(__file__).resolve().parents[2] / "map/k8s/field-capture-public-readonly.yaml"
NAME = "map-field-capture-public-readonly"


def test_public_fallback_preserves_readonly_tls_and_avoids_migrations() -> None:
    """Require verified TLS, read-only transactions, and database-backed readiness."""
    deployment, service, _ = manifest_documents(MANIFEST)
    pod = pod_spec_of(deployment)
    assert not pod.get("initContainers")
    assert pod["automountServiceAccountToken"] is False
    assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-east"
    api = pod["containers"][0]
    assert "@sha256:" in api["image"]
    env = {item["name"]: item for item in api["env"]}
    assert env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis-east-rw.ihv-cenic.svc"
    assert env["PGSSLMODE"]["value"] == "verify-full"
    assert env["PGSSLROOTCERT"]["value"] == "/db-ca/tls.crt"
    assert (
        env["PGOPTIONS"]["value"]
        == "-c default_transaction_read_only=on -c statement_timeout=15000"
    )
    assert api["readinessProbe"]["httpGet"]["path"] == "/v1/public/scout/events"
    assert api["livenessProbe"]["httpGet"]["path"] == "/healthz"
    assert api["volumeMounts"] == [{"name": "db-ca", "mountPath": "/db-ca", "readOnly": True}]
    assert pod["volumes"] == [
        {
            "name": "db-ca",
            "secret": {
                "secretName": "map-postgis-native-ca",
                "items": [{"key": "tls.crt", "path": "tls.crt"}],
            },
        }
    ]
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["selector"] == {"app": NAME}


def test_ingress_exposes_only_public_scout_reads() -> None:
    """Keep private routes, mutations, authentication, and writer routing unchanged."""
    deployment, _, ingress = manifest_documents(MANIFEST)
    assert deployment["metadata"]["name"] == NAME
    assert ingress["spec"]["ingressClassName"] == "haproxy"
    assert ingress["metadata"]["annotations"] == {
        "haproxy-ingress.github.io/rewrite-target": "/v1/public/scout"
    }
    rules = ingress["spec"]["rules"]
    assert len(rules) == 1
    assert rules[0]["host"] == "map-ihv-cenic.nrp-nautilus.io"
    assert rules[0]["http"]["paths"] == [
        {
            "path": "/field-capture-api/v1/public/scout",
            "pathType": "Prefix",
            "backend": {"service": {"name": NAME, "port": {"number": 8080}}},
        }
    ]
    original = manifest_documents(MANIFEST.parent / "field-capture.yaml")
    canonical = manifest_resource(original, "Deployment")
    for container in pod_spec_of(canonical)["containers"]:
        env = {item["name"]: item for item in container["env"]}
        assert env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis"
