"""Regression coverage for the Dagster Kubernetes runtime contract."""

from __future__ import annotations

from pathlib import Path

import yaml


def test_local_and_image_dagster_dependencies_share_one_pinned_contract() -> None:
    """Local definitions and the runtime image must resolve the same Dagster stack."""

    requirements = [
        line
        for line in Path("requirements-dagster.txt").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    dockerfile = Path("ingestion/dagster/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = Path("ingestion/dagster/build_dagster_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )

    assert requirements == [
        "dagster==1.13.18",
        "dagster-aws==0.29.18",
        "dagster-k8s==0.29.18",
        "dagster-postgres==0.29.18",
        "dagster-webserver==1.13.18",
        "SQLAlchemy==2.0.52",
    ]
    assert "COPY requirements-dagster.txt /tmp/requirements-dagster.txt" in dockerfile
    assert "--requirement /tmp/requirements-dagster.txt" in dockerfile
    assert '"${VIRTUAL_ENV}/bin/pip" check' in dockerfile
    for module_name in ("dagster", "dagster_k8s", "dagster_postgres", "dagster_webserver"):
        assert f"import {module_name}" in dockerfile
    assert 'assert engine.dialect.dbapi.__name__ == "psycopg2"' in dockerfile
    for requirement in requirements:
        assert f'"{requirement}"' not in dockerfile
    assert (
        'cp "${dagster_requirements_path}" '
        '"${tmpdir}/context/requirements-dagster.txt"' in build_script
    )
    assert (
        'WAIT_TIMEOUT=60m "${root}/k8s/wait_job.sh" '
        '"${job_name}" "${K8S_NAMESPACE}"' in build_script
    )


def test_make_runs_dagster_tests_once_in_the_isolated_environment() -> None:
    """Keep the complete Dagster suite required without loading it in general pytest."""

    makefile = Path("Makefile").read_text(encoding="utf-8")

    assert "DAGSTER_PYTHON ?= ./map/.venv/bin/python" in makefile
    assert "DAGSTER_TEST_PATHS = $(wildcard tests/test_map_ingestion_dagster_*.py)" in makefile
    assert "--ignore-glob='tests/test_map_ingestion_dagster_*.py'" in makefile
    assert "$(MAKE) --no-print-directory test-dagster" in makefile
    assert "$(DAGSTER_PYTEST) -W error $(DAGSTER_TEST_PATHS)" in makefile


def test_map_envrc_activates_the_isolated_dagster_environment() -> None:
    """Keep the map-local shell environment aligned with the Makefile boundary."""

    envrc = Path("map/.envrc").read_text(encoding="utf-8")
    makefile = Path("Makefile").read_text(encoding="utf-8")

    assert 'export VIRTUAL_ENV="$PWD/.venv"' in envrc
    assert 'PATH_add "$VIRTUAL_ENV/bin"' in envrc
    assert "python3.14 -m venv .venv" in envrc
    assert "python3.14 -m venv map/.venv" in makefile
    assert "':(glob)**/.envrc'" in makefile


def test_dagster_runtime_bakes_shared_packages_without_source_configmaps() -> None:
    """Cluster Dagster pods must load every product package from one image revision."""

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    dockerfile = Path("ingestion/dagster/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = Path("ingestion/dagster/build_dagster_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )

    for source_configmap in (
        "map-dagster-ingestion-code",
        "map-dagster-odm-contract-hotfix",
        "map-dagster-scripts",
        "map-dagster-ihv-shared",
        "map-dagster-gis-scripts",
        "map-dagster-gis-kmz",
        "map-dagster-ihv-sorter",
        "map-dagster-fixtures",
    ):
        assert source_configmap not in manifest

    expected_copies = (
        "COPY ingestion/ /workspace/ingestion/",
        "COPY map/postgres_json.py /workspace/map/postgres_json.py",
        "COPY map/s3_client.py /workspace/map/s3_client.py",
        "COPY mcp/src/ihv/ /workspace/ihv/",
        "COPY storage/__init__.py /workspace/storage/__init__.py",
        "COPY storage/scripts/__init__.py storage/scripts/s3_operation_lock.py "
        "storage/scripts/s3_operation_lock_stores.py /workspace/storage/scripts/",
        "COPY ingestion/sorter/ /workspace/ingestion/sorter/",
        "COPY GIS/scripts/ /workspace/GIS/scripts/",
        "COPY GIS/kmz/ /workspace/GIS/kmz/",
        "COPY map/fixtures/datasets/ /workspace/map/fixtures/datasets/",
    )
    for copy_instruction in expected_copies:
        assert copy_instruction in dockerfile
    assert "ENV PYTHONPATH=/workspace" in dockerfile
    assert "storage/s3_cli.py" in dockerfile
    assert "storage/nextcloud_temp_files.py" in dockerfile
    assert "common/file_hashes.py" in dockerfile
    assert "common/geographic_distance.py" in dockerfile
    assert "COPY k8s/k8s_service_account.py" in dockerfile
    assert (
        "COPY ingestion/dagster/k8s/sitecustomize.py /workspace/sitecustomize.py" in dockerfile
    )
    assert 'cp "${root}/storage/s3_cli.py"' in build_script
    assert 'cp "${root}/storage/nextcloud_temp_files.py"' in build_script
    assert 'cp "${root}/common/file_hashes.py"' in build_script
    assert 'cp "${root}/common/geographic_distance.py"' in build_script
    assert 'cp "${root}/storage/scripts/s3_operation_lock.py"' in build_script
    assert 'cp "${root}/storage/scripts/s3_operation_lock_stores.py"' in build_script
    assert 'cp "${root}/k8s/k8s_service_account.py"' in build_script
    assert 'cp "${root}/ingestion/dagster/k8s/sitecustomize.py"' in build_script
    assert 'cp "${root}/storage/s3_uri.py"' in build_script
    assert "common/time_helpers.py" in dockerfile
    assert 'cp "${root}/common/time_helpers.py"' in build_script
    assert "common/numeric_values.py" in dockerfile
    assert 'cp "${root}/common/numeric_values.py"' in build_script
    assert "common/summary_values.py" in dockerfile
    assert 'cp "${root}/common/summary_values.py"' in build_script
    assert "common/text_values.py" in dockerfile
    assert 'cp "${root}/common/text_values.py"' in build_script
    assert "import GIS.scripts.ugcs_route_points" in dockerfile
    assert "import GIS.scripts.xml_namespaces" in dockerfile
    assert (
        'PYTHONDONTWRITEBYTECODE=1 python -c "import GIS.scripts.ugcs_route_points; '
        "import GIS.scripts.xml_namespaces; import ingestion.spatial_boundary_fit;"
        in dockerfile
    )
    assert "import common.numeric_values" in dockerfile
    assert "import common.summary_values" in dockerfile
    assert "import common.text_values" in dockerfile
    assert 'cp "${root}/common/environment.py"' in build_script
    assert 'cp "${root}/map/postgres_json.py"' in build_script
    assert 'cp "${root}/map/s3_client.py"' in build_script
    assert 'cp -R "${root}/mcp/src/ihv"' in build_script


def test_dagster_services_use_scratch_while_workers_keep_shared_artifacts() -> None:
    """Service startup has no PVC dependency; current step workers retain shared outputs."""

    documents = [
        document
        for document in yaml.safe_load_all(
            Path("ingestion/dagster/k8s/dagster.yaml").read_text()
        )
        if document
    ]
    webserver = next(
        item
        for item in documents
        if item.get("kind") == "Deployment"
        and item["metadata"]["name"] == "map-dagster-webserver"
    )
    daemon = next(
        item
        for item in documents
        if item.get("kind") == "Deployment"
        and item["metadata"]["name"] == "map-dagster-daemon"
    )
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    artifact_pvc = next(
        item
        for item in documents
        if item.get("kind") == "PersistentVolumeClaim"
        and item["metadata"]["name"] == "map-dagster-data-west-v1"
    )

    webserver_spec = webserver["spec"]["template"]["spec"]
    webserver_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in webserver_spec["containers"][0]["volumeMounts"]
    }
    webserver_volumes = {volume["name"]: volume for volume in webserver_spec["volumes"]}
    daemon_mounts = {
        mount["name"]: mount["mountPath"]
        for mount in daemon["spec"]["template"]["spec"]["containers"][0]["volumeMounts"]
    }
    daemon_volumes = {
        volume["name"]: volume for volume in daemon["spec"]["template"]["spec"]["volumes"]
    }
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    launcher_config = instance_config["run_launcher"]["config"]

    for pod, mounts, volumes in (
        (webserver_spec, webserver_mounts, webserver_volumes),
        (daemon["spec"]["template"]["spec"], daemon_mounts, daemon_volumes),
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
        Path("ingestion/dagster/k8s/dagster-data-v6-migrate.yaml").read_text(encoding="utf-8")
    )
    pod_spec = migration["spec"]["template"]["spec"]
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

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    dockerfile = Path("ingestion/dagster/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    documents = [document for document in yaml.safe_load_all(manifest) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    launcher_config = instance_config["run_launcher"]["config"]

    assert "procps" in dockerfile
    assert "boto3>=1.43.74" in dockerfile
    assert '"psycopg2-binary>=2.9.12,<3"' in dockerfile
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

    documents = [
        document
        for document in yaml.safe_load_all(
            Path("ingestion/dagster/k8s/dagster-run-pod-health.yaml").read_text()
        )
        if document
    ]
    cronjob = next(
        item
        for item in documents
        if item.get("kind") == "CronJob"
        and item["metadata"]["name"] == "map-dagster-run-pod-health"
    )
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]

    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": [
                "k8s-chase-ci-05.calit2.optiputer.net",
                "gpn-cisco1-nautilus.greatplains.net",
                "gpn-cisco2-nautilus.greatplains.net",
                "gpn-fiona-mizzou-7.rnet.missouri.edu",
                "pas.pitt.net.internet2.edu",
                "pas.hart2.net.internet2.edu",
                "hcc-chase-shor-c4705.unl.edu",
                "nautilus01.hsrn.nyu.edu",
                "k8s-3090-01.usd.edu",
                "ry-gpu-15.sdsc.optiputer.net",
                "ry-gpu-16.sdsc.optiputer.net",
                "tusk-ps.sox.net",
                "nautilus-ext-gpu01.fullerton.edu",
                "hcc-prp-c5038.unl.edu",
                "hcc-chase-shor-c4709.unl.edu",
            ],
        }
    ]


def test_dagster_manifest_declares_direct_unsorted_step_pod_settings() -> None:
    """Unsorted extraction must own its deployed step-pod environment family."""

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    documents = [document for document in yaml.safe_load_all(manifest) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    launcher_env = yaml.safe_load(instance["data"]["dagster.yaml"])["run_launcher"]["config"][
        "env_vars"
    ]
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
        deployment = next(
            item
            for item in documents
            if item.get("kind") == "Deployment" and item["metadata"]["name"] == deployment_name
        )
        deployment_env = {
            item["name"]: str(item["value"])
            for item in deployment["spec"]["template"]["spec"]["containers"][0]["env"]
            if item["name"] in expected_env
        }
        assert deployment_env == expected_env


def test_dagster_postgres_connect_timeout_covers_services_and_run_pods() -> None:
    """A stuck first Postgres connection must not block service startup forever."""

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    documents = [document for document in yaml.safe_load_all(manifest) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    launcher_env = yaml.safe_load(instance["data"]["dagster.yaml"])["run_launcher"]["config"][
        "env_vars"
    ]
    assert "PGCONNECT_TIMEOUT=5" in launcher_env

    for deployment_name in ("map-dagster-webserver", "map-dagster-daemon"):
        deployment = next(
            item
            for item in documents
            if item.get("kind") == "Deployment" and item["metadata"]["name"] == deployment_name
        )
        env = {
            item["name"]: item["value"]
            for item in deployment["spec"]["template"]["spec"]["containers"][0]["env"]
            if "value" in item
        }
        assert env["PGCONNECT_TIMEOUT"] == "5"


def test_dagster_runtime_bakes_ingestion_code_into_the_immutable_image() -> None:
    """The product workspace and temporary hotfixes must share one image revision."""

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    dockerfile = Path("ingestion/dagster/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = Path("ingestion/dagster/build_dagster_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )

    assert "map-dagster-ingestion-code" not in manifest
    assert "COPY ingestion/ /workspace/ingestion/" in dockerfile
    assert "COPY map/postgres_json.py /workspace/map/postgres_json.py" in dockerfile
    assert "test -f /workspace/GIS/kmz/kml_tree_queries.py" in dockerfile
    assert "test -f /workspace/GIS/kmz/kml_tree_mutations.py" in dockerfile
    assert 'cp -R "${root}/ingestion/." "${tmpdir}/context/ingestion/"' in build_script
    assert 'cp "${root}/map/postgres_json.py"' in build_script
    assert "map-dagster-odm-contract-hotfix" not in manifest
    assert "map-dagster-direct-odm-job-hotfix" not in manifest


def test_dagster_step_executor_has_required_rbac() -> None:
    """The Kubernetes step executor needs status reads and cleanup permissions."""

    documents = [
        document
        for document in yaml.safe_load_all(
            Path("ingestion/dagster/k8s/dagster.yaml").read_text()
        )
        if document
    ]
    role = next(
        item
        for item in documents
        if item.get("kind") == "Role"
        and item["metadata"]["name"] == "map-dagster-run-launcher"
    )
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
    documents = yaml.safe_load_all(Path("ingestion/dagster/k8s/dagster.yaml").read_text())
    services = [doc for doc in documents if doc and doc["kind"] == "Deployment"]
    for service in services:
        container = service["spec"]["template"]["spec"]["containers"][0]
        env = {item["name"]: item for item in container["env"]}
        assert env["MAP_DIRECT_ODM_APPROVAL_PROBE"]["value"] == "webdav"
        for key in ("WEBDAV_USER", "WEBDAV_PASS"):
            assert env[key]["valueFrom"]["secretKeyRef"] == {
                "name": "ihv-dagster-webdav-credentials",
                "key": key,
            }


def test_webdav_and_workers_share_the_recovered_west_directory() -> None:
    """Keep approval URLs attached to the files that workers actually read."""
    docs = list(yaml.safe_load_all(Path("ingestion/dagster/k8s/dagster.yaml").read_text()))
    instance = next(
        d for d in docs if d and d["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    launcher = yaml.safe_load(instance["data"]["dagster.yaml"])["run_launcher"]["config"]
    webdav = next(
        d
        for d in yaml.safe_load_all(
            Path("ingestion/dagster/k8s/dagster-pvc-webdav.yaml").read_text()
        )
        if d and d["kind"] == "Deployment"
    )
    pod = webdav["spec"]["template"]["spec"]
    mount = pod["containers"][0]["volumeMounts"][0]
    assert mount["mountPath"] == "/data/map-ingestion"
    assert mount["subPath"] == launcher["volume_mounts"][0]["sub_path"]
    assert (
        pod["volumes"][0]["persistentVolumeClaim"]["claimName"]
        == (launcher["volumes"][0]["persistent_volume_claim"]["claim_name"])
    )
    assert pod["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
    assert "kubernetes.io/hostname" not in pod["nodeSelector"]
