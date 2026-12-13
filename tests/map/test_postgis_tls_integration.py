"""Guard primary availability and private-key scope in the source TLS integration."""

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def test_reload_failure_does_not_gate_primary_or_mount_private_ca():
    """The reload sidecar has no probes or data mount, and the CA volume holds only tls.crt."""
    documents = manifest_documents(Path("map/k8s/postgis-pgstac.yaml"))
    source = manifest_resource(documents, "StatefulSet")
    spec = pod_spec_of(source)
    containers = {c["name"]: c for c in spec["containers"]}
    reload = containers["tls-reload"]
    assert not {"readinessProbe", "livenessProbe", "startupProbe"} & reload.keys()
    assert containers["postgis"]["readinessProbe"]["exec"]["command"] == [
        "sh",
        "/writer-guard/probe.sh",
        "readiness",
    ]
    assert "max_slot_wal_keep_size=4GB" in containers["postgis"]["args"]
    assert "wal_keep_size=2GB" in containers["postgis"]["args"]
    volumes = {v["name"]: v for v in spec["volumes"]}
    assert volumes["postgis-data"]["persistentVolumeClaim"]["claimName"] == "map-postgis-data"
    assert volumes["tls-ca"]["secret"]["items"] == [{"key": "tls.crt", "path": "tls.crt"}]
    assert volumes["tls-server"]["secret"]["defaultMode"] == 0o440
    assert spec["securityContext"]["fsGroup"] == 70
    assert reload["securityContext"]["runAsUser"] == 70
    assert all(m["name"] != "postgis-data" for m in reload["volumeMounts"])


def test_certificate_monitor_follows_canonical_endpoint_without_native_reload_dependency():
    """The certificate monitor checks the Service host and does not depend on reload health."""
    monitor, native = manifest_documents(Path("map/k8s/postgis-tls-health.yaml"))
    spec = pod_spec_of(monitor)
    assert spec["automountServiceAccountToken"] is False
    assert "nodeSelector" not in spec
    node_affinity = spec["affinity"]["nodeAffinity"]
    assert node_affinity["preferredDuringSchedulingIgnoredDuringExecution"] == [
        {
            "weight": 100,
            "preference": {
                "matchExpressions": [
                    {
                        "key": "topology.kubernetes.io/region",
                        "operator": "In",
                        "values": ["us-west"],
                    }
                ]
            },
        }
    ]
    assert (
        node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"][
            0
        ]["matchExpressions"][0]["key"]
        == "kubernetes.io/hostname"
    )
    command = spec["containers"][0]["command"]
    assert command[command.index("--minimum-validity-days") + 1] == "21"
    assert command[command.index("--host") + 1] == "map-postgis.ihv-cenic.svc"
    assert "--reload-health-port" not in command
    assert native["metadata"]["name"] == "map-postgis-native-reload-health"
    assert native["spec"]["suspend"] is True
    assert pod_spec_of(native)["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
    assert monitor["spec"].get("suspend", False) is False
    assert len(spec["volumes"]) == 1
    assert spec["volumes"][0]["secret"]["items"] == [{"key": "tls.crt", "path": "tls.crt"}]


def test_native_reload_monitor_is_independent_and_has_no_credentials():
    """The native reload check runs once with no token, volumes, or environment."""
    _, monitor = manifest_documents(Path("map/k8s/postgis-tls-health.yaml"))
    job = monitor["spec"]["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 0
    spec = pod_spec_of(monitor)
    assert spec["automountServiceAccountToken"] is False
    assert "volumes" not in spec
    container = spec["containers"][0]
    assert "volumeMounts" not in container
    assert "env" not in container and "envFrom" not in container
    assert container["command"] == [
        "python",
        "-c",
        "from map.postgres.postgres_tls_probe import check_reload_health; "
        'check_reload_health("map-postgis-source-metrics.ihv-cenic.svc", 8081)',
    ]


def test_tls_checks_allow_a_slow_first_download_and_end_before_the_next_run():
    """A first image download took 6 minutes on December 3 and failed a 180-second check.

    The probe bounds each socket operation, so the Job deadline only has to cover the
    download. Each check still ends before its next 15-minute schedule.
    """
    monitors = [
        *manifest_documents(Path("map/k8s/postgis-tls-health.yaml")),
        yaml.safe_load(Path("vision/k8s/cvat-postgres-tls-health.yaml").read_text()),
    ]
    assert len(monitors) == 3
    for monitor in monitors:
        assert monitor["spec"]["schedule"] == "*/15 * * * *"
        assert monitor["spec"]["concurrencyPolicy"] == "Forbid"
        assert 600 <= monitor["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] < 15 * 60
