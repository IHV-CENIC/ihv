"""Dagster dependencies, isolated test discovery, and immutable image payloads."""

from __future__ import annotations

from pathlib import Path
import re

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
        'WAIT_TIMEOUT=60m "${root}/k8s/jobs/wait_job.sh" '
        '"${job_name}" "${K8S_NAMESPACE}"' in build_script
    )


def test_make_runs_dagster_tests_once_in_the_isolated_environment() -> None:
    """Keep the complete Dagster suite required without loading it in general pytest."""

    makefile = Path("Makefile").read_text(encoding="utf-8")

    assert "DAGSTER_PYTHON ?= ./map/.venv/bin/python" in makefile
    assert (
        "DAGSTER_TEST_PATHS = $(wildcard "
        "tests/ingestion/dagster/test_map_ingestion_dagster_*.py)" in makefile
    )
    assert (
        "--ignore-glob='tests/ingestion/dagster/test_map_ingestion_dagster_*.py'" in makefile
    )
    assert "$(MAKE) --no-print-directory test-dagster" in makefile
    assert (
        "$(DAGSTER_PYTEST) -W error -n $(TEST_WORKERS) "
        "--durations=25 $(DAGSTER_TEST_PATHS)" in makefile
    )


def test_map_envrc_activates_the_isolated_dagster_environment() -> None:
    """Keep the map-local shell environment aligned with the Makefile boundary."""

    envrc = Path("map/environment/.envrc").read_text(encoding="utf-8")
    makefile = Path("Makefile").read_text(encoding="utf-8")

    assert 'export VIRTUAL_ENV="${map_env_root}/.venv"' in envrc
    assert 'PATH_add "$VIRTUAL_ENV/bin"' in envrc
    assert "python3.14 -m venv map/.venv" in envrc
    assert "python3.14 -m venv map/.venv" in makefile
    assert "':(glob)**/.envrc'" in makefile


def test_dagster_image_omits_tls_startup_hook() -> None:
    """Keep the old Kubernetes TLS override out of the Dagster image."""
    dagster = Path("ingestion/dagster")
    dockerfile = (dagster / "k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = (dagster / "build_dagster_image_in_k8s.sh").read_text(encoding="utf-8")
    assert not (dagster / "k8s/sitecustomize.py").exists()
    assert "sitecustomize.py" not in dockerfile
    assert "sitecustomize.py" not in build_script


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
        "COPY map/postgres/postgres_json.py /workspace/map/postgres/postgres_json.py",
        "COPY storage/s3/s3_client.py /workspace/storage/s3/s3_client.py",
        "COPY storage/s3/__init__.py /workspace/storage/s3/__init__.py",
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
    assert "storage/s3/s3_cli.py" in dockerfile
    assert "storage/diagnostics/nextcloud_temp_files.py" in dockerfile
    assert "common/io/file_hashes.py" in dockerfile
    assert "common/values/geographic_distance.py" in dockerfile
    assert "COPY k8s/runtime/k8s_service_account.py" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_cli.py"'
        in build_script
    )
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/diagnostic'
        's/nextcloud_temp_files.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/file_hashes.py"'
        in build_script
    )
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/geog'
        'raphic_distance.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/scripts/s3'
        '_operation_lock.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/scripts/s3'
        '_operation_lock_stores.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/runtime/k8s_se'
        'rvice_account.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_uri.py"'
        in build_script
    )
    assert "common/values/time_helpers.py" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/time'
        '_helpers.py"'
    ) in build_script
    assert "common/values/numeric_values.py" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/nume'
        'ric_values.py"'
    ) in build_script
    assert "common/values/summary_values.py" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/summ'
        'ary_values.py"'
    ) in build_script
    assert "common/values/text_values.py" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/text'
        '_values.py"'
    ) in build_script
    assert "import GIS.scripts.ugcs_route_points" in dockerfile
    assert "import GIS.scripts.xml_namespaces" in dockerfile
    assert (
        'PYTHONDONTWRITEBYTECODE=1 python -c "import GIS.scripts.ugcs_route_points; '
        "import GIS.scripts.xml_namespaces; import ingestion.spatial.spatial_boundary_fit;"
        in dockerfile
    )
    assert "import common.values.numeric_values" in dockerfile
    assert "import common.values.summary_values" in dockerfile
    assert "import common.values.text_values" in dockerfile
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/envi'
        'ronment.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postg'
        'res_json.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_client.py"'
        in build_script
    )
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/subproce'
        'ss_helpers.py"'
    ) in build_script
    assert "common/io/subprocess_helpers.py" in dockerfile
    assert "mcp/src/ihv" not in dockerfile
    assert "mcp/src/ihv" not in build_script


def test_dagster_runtime_bakes_ingestion_code_into_the_immutable_image() -> None:
    """The product workspace and temporary hotfixes must share one image revision."""

    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    dockerfile = Path("ingestion/dagster/k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = Path("ingestion/dagster/build_dagster_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )

    assert "map-dagster-ingestion-code" not in manifest
    assert "COPY ingestion/ /workspace/ingestion/" in dockerfile
    assert (
        "COPY map/postgres/postgres_json.py /workspace/map/postgres/postgres_json.py"
        in dockerfile
    )
    assert "test -f /workspace/GIS/kmz/kml_tree_queries.py" in dockerfile
    assert "test -f /workspace/GIS/kmz/kml_tree_mutations.py" in dockerfile
    assert 'cp -R "${root}/ingestion/." "${tmpdir}/context/ingestion/"' in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postg'
        'res_json.py"'
    ) in build_script
    assert "map-dagster-odm-contract-hotfix" not in manifest
    assert "map-dagster-direct-odm-job-hotfix" not in manifest


def test_dagster_services_and_run_pods_pin_one_image() -> None:
    """The webserver, the daemon, and each run Pod must load one image revision.

    A deploy changes the run launcher ``job_image`` and both Deployment images by hand.
    """
    manifest = Path("ingestion/dagster/k8s/dagster.yaml").read_text(encoding="utf-8")
    documents = [doc for doc in yaml.safe_load_all(manifest) if doc]
    (instance,) = [
        doc
        for doc in documents
        if doc["kind"] == "ConfigMap" and "dagster.yaml" in doc.get("data", {})
    ]
    launcher = yaml.safe_load(instance["data"]["dagster.yaml"])["run_launcher"]["config"]
    deployments = {
        doc["metadata"]["name"]: [
            c["image"] for c in doc["spec"]["template"]["spec"]["containers"]
        ]
        for doc in documents
        if doc["kind"] == "Deployment"
    }

    assert set(deployments) == {"map-dagster-webserver", "map-dagster-daemon"}
    images = {
        launcher["job_image"],
        *(image for pins in deployments.values() for image in pins),
    }
    assert len(images) == 1, images
    assert re.fullmatch(
        r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:[0-9a-f]{64}",
        images.pop(),
    )
