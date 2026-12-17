"""Dagster service storage, worker settings, placement, and access contracts."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import yaml
from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest

from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)
from tests.support.map_ingestion_dagster_test_support import (
    DAGSTER_MANIFEST,
    dagster_instance_config,
    dagster_manifest_resource,
    dagster_manifest_resources,
)
from tests.support.python_pin_support import pip_packages


def test_dagster_services_use_scratch_while_workers_keep_shared_artifacts() -> None:
    """Service startup has no PVC dependency; current step workers retain shared outputs."""

    webserver = dagster_manifest_resource("Deployment", "map-dagster-webserver")
    daemon = dagster_manifest_resource("Deployment", "map-dagster-daemon")
    artifact_pvc = dagster_manifest_resource(
        "PersistentVolumeClaim", "map-dagster-data-west-v1"
    )

    webserver_spec = pod_spec_of(webserver)
    webserver_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in webserver_spec["containers"][0]["volumeMounts"]
    }
    webserver_volumes = {volume["name"]: volume for volume in webserver_spec["volumes"]}
    daemon_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in pod_spec_of(daemon)["containers"][0]["volumeMounts"]
    }
    daemon_volumes = {volume["name"]: volume for volume in pod_spec_of(daemon)["volumes"]}
    instance_config = dagster_instance_config()
    launcher_config = instance_config["run_launcher"]["config"]

    for pod, mounts, volumes in (
        (webserver_spec, webserver_mounts, webserver_volumes),
        (pod_spec_of(daemon), daemon_mounts, daemon_volumes),
    ):
        assert mounts["dagster-service-scratch"] == "/var/lib/map-ingestion"
        assert volumes["dagster-service-scratch"]["emptyDir"] == {"sizeLimit": "2Gi"}
        assert not any("persistentVolumeClaim" in v for v in volumes.values())
        assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
    logs = instance_config["compute_logs"]
    assert logs["class"] == "S3ComputeLogManager"
    assert logs["config"]["endpoint_url"] == {"env": "S3_ENDPOINT_URL"}
    assert logs["config"]["upload_interval"] == 30
    assert launcher_config["instance_config_map"] == "map-dagster-instance-west-v2"
    assert (
        instance_config["local_artifact_storage"]["config"]["base_dir"]
        == "/var/lib/map-ingestion/dagster-storage"
    )
    assert launcher_config["volume_mounts"][0]["name"] == "dagster-data"
    assert launcher_config["volume_mounts"][0]["mount_path"] == "/var/lib/map-ingestion"
    assert (
        launcher_config["volumes"][0]["persistent_volume_claim"]["claim_name"]
        == "map-dagster-data-west-v1"
    )
    # The storage cutover must not serialize otherwise independent Dagster runs.
    assert instance_config["run_coordinator"]["class"] == "MediaReportRunCoordinator"
    from ingestion.dagster.dagster_report_queue import MediaReportRunCoordinator

    assert MediaReportRunCoordinator().get_run_queue_config().max_concurrent_runs == 10
    assert "max_concurrent_runs" not in launcher_config
    assert artifact_pvc["spec"]["accessModes"] == ["ReadWriteMany"]
    assert artifact_pvc["spec"]["storageClassName"] == "rook-cephfs"
    assert artifact_pvc["spec"]["resources"]["requests"]["storage"] == "100Gi"
    assert launcher_config["volume_mounts"][0]["sub_path"] == "map-ingestion-west"
    assert launcher_config["run_k8s_config"]["pod_spec_config"]["node_selector"] == {
        "topology.kubernetes.io/region": "us-west"
    }


def test_dagster_v6_migration_job_uses_the_recoverable_source_mount() -> None:
    """Keep the one-time CephFS cutover reproducible without direct node assignment."""

    migration = yaml.safe_load(
        Path("ingestion/deploy/dagster/k8s/dagster-data-v6-migrate.yaml").read_text(
            encoding="utf-8"
        )
    )
    pod_spec = pod_spec_of(migration)
    mounts = {mount["name"]: mount for mount in pod_spec["containers"][0]["volumeMounts"]}
    volumes = {volume["name"]: volume for volume in pod_spec["volumes"]}

    assert "nodeName" not in pod_spec
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"][0]["values"] == [
        "pas.phil.net.internet2.edu"
    ]
    assert mounts["source"]["readOnly"] is True
    assert mounts["source"]["subPath"] == "map-ingestion"
    assert volumes["source"]["persistentVolumeClaim"]["claimName"] == "map-dagster-data-v5"
    assert (
        volumes["destination"]["persistentVolumeClaim"]["claimName"] == "map-dagster-data-v6"
    )
    command = pod_spec["containers"][0]["args"][0]
    assert "--exclude=./dagster-storage" in command
    assert "--exclude=./reports/unsorted-media-intake-set-parts" in command
    assert "--exclude=./reports/sorted-media-metadata-set-parts" in command
    assert "--exclude=./cache" in command
    assert ".migration-from-v5-complete" in command


def test_dagster_runtime_image_includes_ps_and_sorted_set_pod_cap() -> None:
    """The live Dagster image should support process inspection and capped set fan-out."""

    manifest = DAGSTER_MANIFEST.read_text(encoding="utf-8")
    dockerfile = Path("ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )
    launcher_config = dagster_instance_config()["run_launcher"]["config"]

    assert "procps" in dockerfile
    assert {"boto3", "psycopg2-binary"} <= pip_packages(
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster"
    ).keys()
    assert "import boto3" in dockerfile
    assert "ps -o pid= -p 1" in dockerfile
    assert manifest.count("command -v ps >/dev/null") == 2
    assert manifest.count("MAP_REVIEW_ACTION_COPY_WORKERS") == 3
    assert "MAP_REVIEW_ACTION_S3_RUNTIME" not in manifest
    assert manifest.count("MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE") == 3
    assert manifest.count("import boto3") == 2
    assert manifest.count("MAP_SORTED_MEDIA_STEP_AVOID_NODES") == 3
    assert manifest.count("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS") == 3
    assert "MAP_BLOCK_KML_DIR" not in manifest
    assert "MAP_REVIEW_ACTION_COPY_WORKERS=4" in launcher_config["env_vars"]
    assert not any(
        item.startswith("MAP_BLOCK_KML_DIR=") for item in launcher_config["env_vars"]
    )
    assert not any(
        item.startswith("MAP_REVIEW_ACTION_S3_RUNTIME=")
        for item in launcher_config["env_vars"]
    )
    assert "MAP_SORTED_EXTRACTOR_RESOURCE_PROFILE=throughput" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_SET_POD_CONCURRENCY=12" in launcher_config["env_vars"]
    assert "MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT=2" in launcher_config["env_vars"]
    assert (
        "MAP_SORTED_MEDIA_STEP_AVOID_NODES="
        "k8s-a100-01.suncorridor.org,k8s-chase-ci-05.calit2.optiputer.net,"
        "pas.loui.net.internet2.edu,msu-nrp.aglt2.org,"
        "nautilus-it-gpu05.fullerton.edu,nautilus-it-gpu06.fullerton.edu,"
        "nautilus-ext-gpu01.fullerton.edu,hpc-nrp-g1.nmsu.edu,"
        "ren-gp-argo-01.madren.org,nrp-c17.nysernet.org,"
        "dtn-sp.testbeds.rnp.br,nrp-c11.nysernet.org,gpu-17.nrp.mghpcc.org"
        in launcher_config["env_vars"]
    )
    assert (
        "MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS=14400"
        in launcher_config["env_vars"]
    )
    run_avoid_nodes = launcher_config["run_k8s_config"]["pod_spec_config"]["affinity"][
        "node_affinity"
    ]["required_during_scheduling_ignored_during_execution"]["node_selector_terms"][0][
        "match_expressions"
    ][0]["values"]
    assert "k8s-chase-ci-05.calit2.optiputer.net" in run_avoid_nodes
    assert "gpu-17.nrp.mghpcc.org" in run_avoid_nodes


def test_run_pod_health_cronjob_avoids_known_unstable_nodes() -> None:
    """Keep the checker off nodes with observed startup or completion failures."""

    documents = manifest_documents(
        Path("ingestion/deploy/dagster/k8s/dagster-run-pod-health.yaml")
    )
    cronjob = manifest_resource(documents, "CronJob", "map-dagster-run-pod-health")
    pod_spec = pod_spec_of(cronjob)

    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": load_manifest(MANIFEST)["profiles"]["dagster-health"],
        }
    ]


def test_dagster_manifest_declares_direct_unsorted_step_pod_settings() -> None:
    """Unsorted extraction must own its deployed step-pod environment family."""

    manifest = DAGSTER_MANIFEST.read_text(encoding="utf-8")
    launcher_env = dagster_instance_config()["run_launcher"]["config"]["env_vars"]
    expected_env = {
        "MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY": "12",
        "MAP_UNSORTED_I360_REFERENCE_REPORT_PATH": (
            "/var/lib/map-ingestion/reports/i360-gps-reference.json"
        ),
        "MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT": "2",
        "MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS": "14400",
        "MAP_UNSORTED_MEDIA_STEP_AVOID_NODES": (
            "k8s-a100-01.suncorridor.org,k8s-chase-ci-05.calit2.optiputer.net,"
            "pas.loui.net.internet2.edu,"
            "msu-nrp.aglt2.org,nautilus-it-gpu05.fullerton.edu,"
            "nautilus-it-gpu06.fullerton.edu,nautilus-ext-gpu01.fullerton.edu,"
            "hpc-nrp-g1.nmsu.edu,"
            "ren-gp-argo-01.madren.org,nrp-c17.nysernet.org,"
            "dtn-sp.testbeds.rnp.br,nrp-c11.nysernet.org,gpu-17.nrp.mghpcc.org"
        ),
    }

    for name, value in expected_env.items():
        assert manifest.count(name) == 3
        assert f"{name}={value}" in launcher_env

    for deployment_name in ("map-dagster-webserver", "map-dagster-daemon"):
        deployment = dagster_manifest_resource("Deployment", deployment_name)
        deployment_env = {
            item["name"]: str(item["value"])
            for item in pod_spec_of(deployment)["containers"][0]["env"]
            if item["name"] in expected_env
        }
        assert deployment_env == expected_env


def test_dagster_postgres_connect_timeout_covers_services_and_run_pods() -> None:
    """A stuck first Postgres connection must not block service startup forever."""

    launcher_env = dagster_instance_config()["run_launcher"]["config"]["env_vars"]
    assert "PGCONNECT_TIMEOUT=5" in launcher_env

    for deployment_name in ("map-dagster-webserver", "map-dagster-daemon"):
        deployment = dagster_manifest_resource("Deployment", deployment_name)
        env = {
            item["name"]: item["value"]
            for item in pod_spec_of(deployment)["containers"][0]["env"]
            if "value" in item
        }
        assert env["PGCONNECT_TIMEOUT"] == "5"


def test_dagster_webserver_replaces_its_pooled_database_connection_within_a_minute() -> None:
    """A map database switchover must not fail the first GraphQL request after it.

    The webserver keeps one pooled storage connection. A switchover closes it, and with the
    default recycle of one hour the next request fails once with HTTP 500.
    """

    deployment = dagster_manifest_resource("Deployment", "map-dagster-webserver")
    words = pod_spec_of(deployment)["containers"][0]["command"][-1].split()
    assert "dagster-webserver" in " ".join(words)
    recycle = int(words[words.index("--db-pool-recycle") + 1])
    assert 0 < recycle <= 60


def test_dagster_pods_read_the_published_node_exclusion_list() -> None:
    """Daemon, webserver, and run Pods read the list from its ConfigMap, not from the image.

    The mount has no subPath, so kubelet replaces the file when we publish a new list, and the
    next placement reads it without a Dagster build or restart. The image does not carry a copy
    that could hide a missing mount.
    """

    launcher = dagster_instance_config()["run_launcher"]["config"]
    pods = [
        (
            dict(item.split("=", 1) for item in launcher["env_vars"]),
            [
                {
                    "name": mount["name"],
                    "mountPath": mount["mount_path"],
                    "subPath": mount.get("sub_path"),
                    "readOnly": mount.get("read_only"),
                }
                for mount in launcher["volume_mounts"]
            ],
            {volume["name"]: volume.get("config_map") for volume in launcher["volumes"]},
        )
    ]
    for deployment_name in ("map-dagster-webserver", "map-dagster-daemon"):
        pod = pod_spec_of(dagster_manifest_resource("Deployment", deployment_name))
        pods.append(
            (
                {item["name"]: item.get("value") for item in pod["containers"][0]["env"]},
                pod["containers"][0]["volumeMounts"],
                {volume["name"]: volume.get("configMap") for volume in pod["volumes"]},
            )
        )

    for env, mounts, configmaps in pods:
        registry = PurePosixPath(env["IHV_NODE_EXCLUSIONS_PATH"])
        assert registry.name == "cluster-node-exclusions.json.gz"
        (mount,) = [m for m in mounts if m["mountPath"] == str(registry.parent)]
        assert mount.get("subPath") is None
        assert mount["readOnly"] is True
        assert configmaps[mount["name"]]["name"] == "ihv-node-exclusions"

    registry_source = PurePosixPath("k8s/config/cluster-node-exclusions.json")
    sources = (DAGSTER_MANIFEST.parent / "dagster-sources.list").read_text().splitlines()
    assert not [s for s in sources if registry_source.is_relative_to(s.rstrip("/"))]


def test_dagster_step_executor_has_required_rbac() -> None:
    """The Kubernetes step executor needs status reads and cleanup permissions."""

    role = dagster_manifest_resource("Role", "map-dagster-run-launcher")
    rules = role["rules"]

    assert any(
        rule.get("apiGroups") == ["batch"]
        and rule.get("resources") == ["jobs/status"]
        and {"get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
    )
    assert any(
        rule.get("apiGroups") == [""]
        and rule.get("resources") == ["pods"]
        and {"delete", "get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
    )
    assert any(
        rule.get("apiGroups") == [""]
        and rule.get("resources") == ["pods/log", "events"]
        and {"get", "list", "watch"}.issubset(set(rule.get("verbs") or []))
        for rule in rules
    )


def test_dagster_services_probe_worker_approval_without_mounting_it() -> None:
    """Both definition-loading services use the existing internal file credentials."""
    for service in dagster_manifest_resources("Deployment"):
        container = pod_spec_of(service)["containers"][0]
        env = {item["name"]: item for item in container["env"]}
        assert env["MAP_DIRECT_ODM_APPROVAL_PROBE"]["value"] == "webdav"
        for key in ("WEBDAV_USER", "WEBDAV_PASS"):
            assert env[key]["valueFrom"]["secretKeyRef"] == {
                "name": "ihv-dagster-webdav-credentials",
                "key": key,
            }


def test_webdav_and_workers_share_the_recovered_west_directory() -> None:
    """Keep approval URLs attached to the files that workers actually read."""
    launcher = dagster_instance_config()["run_launcher"]["config"]
    webdav = manifest_resource(
        Path("ingestion/deploy/dagster/k8s/dagster-pvc-webdav.yaml"), "Deployment"
    )
    pod = pod_spec_of(webdav)
    mount = pod["containers"][0]["volumeMounts"][0]
    assert mount["mountPath"] == "/data/map-ingestion"
    assert mount["subPath"] == launcher["volume_mounts"][0]["sub_path"]
    assert (
        pod["volumes"][0]["persistentVolumeClaim"]["claimName"]
        == (launcher["volumes"][0]["persistent_volume_claim"]["claim_name"])
    )
    assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
    assert "kubernetes.io/hostname" not in pod["nodeSelector"]
