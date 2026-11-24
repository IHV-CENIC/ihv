"""Guard certificate monitoring without coupling it to CVAT database availability."""

from pathlib import Path
import yaml


def test_cvat_monitor_checks_certificate_without_database_private_credentials():
    monitor = yaml.safe_load(Path("yolo/k8s/cvat-postgres-tls-health.yaml").read_text())
    assert monitor["spec"]["suspend"] is False
    job = monitor["spec"]["jobTemplate"]["spec"]
    assert job["activeDeadlineSeconds"] == 180 and job["backoffLimit"] == 0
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
    assert command[3:6] == ["python", "-m", "map.postgres_tls_probe"]
    assert command[command.index("--host") + 1] == "cvat-postgresql.ihv-cenic.svc"
    assert command[command.index("--reload-health-port") + 1] == "8081"
    assert command[command.index("--minimum-validity-days") + 1] == "21"
    source = yaml.safe_load(
        Path("yolo/k8s/cvat-postgres-regional-source-values.yaml").read_text()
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
    assert reloader["args"][:3] == ["python", "-m", "map.postgres_tls_service"]


def test_cvat_source_defaults_to_nautilus_west():
    values = yaml.safe_load(Path("yolo/k8s/cvat-values.yaml").read_text())
    assert values["postgresql"]["primary"]["nodeSelector"] == {
        "topology.kubernetes.io/region": "us-west"
    }
