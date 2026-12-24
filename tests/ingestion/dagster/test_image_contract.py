"""Dagster dependencies, isolated test discovery, and immutable image payloads."""

from __future__ import annotations

from pathlib import Path

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.map_ingestion_dagster_test_support import (
    DAGSTER_MANIFEST,
    dagster_instance_config,
    dagster_manifest_resources,
)
from tests.support.python_pin_support import requirement_name

DAGSTER_SOURCES = Path("ingestion/deploy/dagster/k8s/dagster-sources.list")


def test_local_and_image_dagster_dependencies_share_one_pinned_contract() -> None:
    """Local definitions and the runtime image must resolve the same Dagster stack."""

    requirements = [
        line
        for line in Path("requirements-dagster.txt").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    dockerfile = Path("ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )
    build_script = Path("ingestion/deploy/dagster/build_dagster_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )

    assert [requirement_name(line) for line in requirements] == [
        "dagster",
        "dagster-aws",
        "dagster-k8s",
        "dagster-postgres",
        "dagster-webserver",
        "sqlalchemy",
    ]
    # Dagster releases its libraries with each core release, at the same patch number.
    versions = dict(line.split("==") for line in requirements)
    core_patch = versions["dagster"].rsplit(".", 1)[1]
    for library in ("dagster-aws", "dagster-k8s", "dagster-postgres"):
        assert versions[library].rsplit(".", 1)[1] == core_patch, library
    assert versions["dagster-webserver"] == versions["dagster"]
    assert "COPY requirements-dagster.txt /tmp/requirements-dagster.txt" in dockerfile
    assert "--requirement /tmp/requirements-dagster.txt" in dockerfile
    assert '"${VIRTUAL_ENV}/bin/pip" check' in dockerfile
    for module_name in ("dagster", "dagster_k8s", "dagster_postgres", "dagster_webserver"):
        assert f"import {module_name}" in dockerfile
    assert 'assert engine.dialect.dbapi.__name__ == "psycopg2"' in dockerfile
    for requirement in requirements:
        assert f'"{requirement}"' not in dockerfile
    assert (
        "requirements-dagster.txt" in DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    )
    assert 'WAIT_TIMEOUT=60m k8s_image_build_publish "${root}"' in build_script


def test_make_runs_dagster_tests_once_in_the_isolated_environment() -> None:
    """Keep the complete Dagster suite required without loading it in general pytest."""

    makefile = Path("Makefile").read_text(encoding="utf-8")

    assert "DAGSTER_PYTHON ?= ./map/.venv/bin/python" in makefile
    assert "DAGSTER_TEST_PATHS = tests/ingestion/dagster\n" in makefile
    assert "--ignore=tests/ingestion/dagster\n" in makefile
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
    deploy = Path("ingestion/deploy/dagster")
    dockerfile = (deploy / "k8s/Dockerfile.dagster").read_text(encoding="utf-8")
    build_script = (deploy / "build_dagster_image_in_k8s.sh").read_text(encoding="utf-8")
    assert not (deploy / "k8s/sitecustomize.py").exists()
    assert "sitecustomize.py" not in dockerfile
    assert "sitecustomize.py" not in build_script


def test_dagster_runtime_bakes_shared_packages_without_source_configmaps() -> None:
    """Cluster Dagster pods must load every product package from one image revision."""

    manifest = DAGSTER_MANIFEST.read_text(encoding="utf-8")
    dockerfile = Path("ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )
    build_script = Path("ingestion/deploy/dagster/build_dagster_image_in_k8s.sh").read_text(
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
        "COPY common/ /workspace/common/",
        "COPY k8s/ /workspace/k8s/",
        "COPY sensors/ /workspace/sensors/",
        "COPY storage/ /workspace/storage/",
        "COPY gis/sensor_sheet/ /workspace/gis/sensor_sheet/",
        "COPY gis/ugcs/ /workspace/gis/ugcs/",
        "COPY map/fixtures/datasets/ /workspace/map/fixtures/datasets/",
    )
    for copy_instruction in expected_copies:
        assert copy_instruction in dockerfile
    assert "ENV PYTHONPATH=/workspace" in dockerfile
    # tests/dev/test_image_source_lists.py checks that each listed path exists and that
    # a COPY reaches it.
    sources = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    assert {
        "common/config/environment.py",
        "common/io/file_hashes.py",
        "common/io/subprocess_helpers.py",
        "common/values/geographic_distance.py",
        "common/values/numeric_values.py",
        "common/values/summary_values.py",
        "common/values/text_values.py",
        "common/values/time_helpers.py",
        "k8s/runtime/k8s_service_account.py",
        "common/postgres/json_adapter.py",
        "storage/scripts/nextcloud_temp_files.py",
        "common/s3/cli.py",
        "common/s3/client.py",
        "common/s3/uri.py",
        "storage/scripts/locks/s3_operation_lock.py",
        "storage/scripts/locks/s3_operation_lock_stores.py",
    } <= set(sources)
    assert '"${root}/ingestion/deploy/dagster/k8s/dagster-sources.list"' in build_script
    assert "import gis.ugcs.route_points" in dockerfile
    assert "import common.gis.xml_namespaces" in dockerfile
    assert (
        'PYTHONDONTWRITEBYTECODE=1 python -c "import gis.ugcs.route_points; '
        "import common.gis.xml_namespaces; import ingestion.spatial.footprints.boundary_fit;"
        in dockerfile
    )
    assert "import common.values.numeric_values" in dockerfile
    assert "import common.values.summary_values" in dockerfile
    assert "import common.values.text_values" in dockerfile
    assert "mcp/src/ihv" not in dockerfile
    assert "mcp/src/ihv" not in build_script
    assert not any(path.startswith("mcp/") for path in sources)


def test_dagster_runtime_bakes_ingestion_code_into_the_immutable_image() -> None:
    """The product workspace and temporary hotfixes must share one image revision."""

    manifest = DAGSTER_MANIFEST.read_text(encoding="utf-8")
    dockerfile = Path("ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )

    assert "map-dagster-ingestion-code" not in manifest
    assert "COPY ingestion/ /workspace/ingestion/" in dockerfile
    assert "COPY common/ /workspace/common/" in dockerfile
    assert "test -f /workspace/common/gis/kml_tree_queries.py" in dockerfile
    assert "test -f /workspace/gis/common/kml_tree_mutations.py" in dockerfile
    sources = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    assert {"ingestion/dagster/", "common/postgres/json_adapter.py"} <= set(sources)
    assert "ingestion/sensors/" not in sources
    assert "map-dagster-odm-contract-hotfix" not in manifest
    assert "map-dagster-direct-odm-job-hotfix" not in manifest


def test_dagster_services_and_run_pods_pin_one_image() -> None:
    """The webserver, the daemon, each run Pod, and its review Jobs must load one image.

    The manifest names the image by digest. No build context holds the manifest, so a digest
    edit rebuilds no image. A run Pod gives its own image to the orthophoto review Jobs that
    it submits, through ``MAP_ORTHOPHOTO_REVIEW_IMAGE``.
    """
    launcher = dagster_instance_config()["run_launcher"]["config"]
    deployments = {
        doc["metadata"]["name"]: [c["image"] for c in pod_spec_of(doc)["containers"]]
        for doc in dagster_manifest_resources("Deployment")
    }
    review_images = [
        value.split("=", 1)[1]
        for value in launcher["env_vars"]
        if value.startswith("MAP_ORTHOPHOTO_REVIEW_IMAGE=")
    ]

    assert set(deployments) == {"map-dagster-webserver", "map-dagster-daemon"}
    assert len(review_images) == 1
    images = {
        launcher["job_image"],
        *review_images,
        *(image for pins in deployments.values() for image in pins),
    }
    assert len(images) == 1
    assert_pinned(images.pop(), OUR_REGISTRY + "ihv-map-dagster")
