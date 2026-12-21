"""Guard certificate monitoring without coupling it to CVAT database availability."""

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


def test_cvat_monitor_checks_certificate_without_database_private_credentials():
    """Check the CVAT certificate with no database secrets and a reloader with no probes."""
    monitor = yaml.safe_load(Path("vision/cvat/k8s/cvat-postgres-tls-health.yaml").read_text())
    assert monitor["spec"]["suspend"] is False
    job = monitor["spec"]["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 0
    spec = job["template"]["spec"]
    assert spec["automountServiceAccountToken"] is False
    assert not any("persistentVolumeClaim" in v for v in spec["volumes"])
    assert spec["volumes"][0]["secret"]["items"] == [{"key": "tls.crt", "path": "tls.crt"}]
    container = spec["containers"][0]
    assert "envFrom" not in container
    settings = {e["name"]: e for e in container["env"]}
    assert not {"PGPASSWORD", "PGUSER", "PGSSLKEY"} & settings.keys()
    assert (
        settings["AWS_SECRET_ACCESS_KEY"]["valueFrom"]["secretKeyRef"]["name"]
        == "s3-credentials"
    )
    command = container["command"]
    assert command[3:6] == ["python", "-m", "map.postgres.postgres_tls_probe"]
    assert command[command.index("--host") + 1] == "cvat-postgresql.ihv-cenic.svc"
    assert command[command.index("--reload-health-port") + 1] == "8081"
    assert command[command.index("--minimum-validity-days") + 1] == "21"
    source = yaml.safe_load(
        Path("vision/cvat/k8s/cvat-postgres-regional-source-values.yaml").read_text()
    )["postgresql"]["primary"]
    assert {
        "name": "tls-health",
        "port": 8081,
        "targetPort": "tls-health",
        "protocol": "TCP",
    } in source["service"]["extraPorts"]
    reloader = source["sidecars"][0]
    assert not {"readinessProbe", "livenessProbe", "startupProbe"} & reloader.keys()
    assert reloader["image"] == container["image"]
    assert reloader["args"][:3] == ["python", "-m", "map.postgres.postgres_tls_service"]
    assert "--tls-only" not in reloader["args"]


def test_cvat_tls_check_and_reloader_share_the_postgis_tls_image():
    """Run the CVAT check and reloader on the PostGIS TLS image and its module paths.

    One digest for both checks means a node downloads the TLS image once.
    """
    monitor = yaml.safe_load(Path("vision/cvat/k8s/cvat-postgres-tls-health.yaml").read_text())
    container = pod_spec_of(monitor)["containers"][0]
    postgis_images = {
        pod_spec_of(cronjob)["containers"][0]["image"]
        for cronjob in manifest_documents(Path("map/k8s/postgis-tls-health.yaml"))
    }
    assert postgis_images == {container["image"]}
    command = container["command"]
    reloader = yaml.safe_load(
        Path("vision/cvat/k8s/cvat-postgres-regional-source-values.yaml").read_text()
    )["postgresql"]["primary"]["sidecars"][0]
    for module in (command[command.index("-m") + 1], reloader["args"][2]):
        assert Path(*module.split(".")).with_suffix(".py").is_file(), module


def test_cvat_source_defaults_to_nautilus_west():
    """Schedule the CVAT database primary in the us-west region by default."""
    values = yaml.safe_load(Path("vision/cvat/k8s/cvat-values.yaml").read_text())
    assert values["postgresql"]["primary"]["nodeSelector"] == {
        "topology.kubernetes.io/region": "us-west"
    }
