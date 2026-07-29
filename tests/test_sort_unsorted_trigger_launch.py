"""Regression coverage for the manual sort-unsorted Job trigger."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import read_lines
from sort_unsorted_launch_support import (
    SORT_UNSORTED_TRIGGER_RUN_ID,
    build_trigger_env,
    setup_sort_unsorted_trigger_harness,
    write_sort_unsorted_trigger_kubectl,
)


def test_trigger_sort_unsorted_job_uses_shared_render_apply_helper(
    tmp_path: Path,
) -> None:
    """Keep the manual sorter Job trigger on the shared sorter render/apply helper."""
    harness = setup_sort_unsorted_trigger_harness(
        tmp_path,
        "trigger-logs",
        "trigger-bin",
    )
    write_sort_unsorted_trigger_kubectl(harness)

    env = build_trigger_env(os.environ.copy(), harness)

    proc = subprocess.run(
        [
            "/bin/bash",
            str(harness.temp_repo / "scripts" / "trigger_sort_unsorted_job.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert f"Creating Job ihv-sort-unsorted-{SORT_UNSORTED_TRIGGER_RUN_ID}" in proc.stdout
    assert "Streaming logs from pod demo-pod" in proc.stdout
    assert read_lines(harness.logs_dir / "render.log") == [
        f"template={harness.temp_repo / 'mcp' / 'k8s' / 'sort-unsorted-job.yaml'}",
        f"JOB_NAME=ihv-sort-unsorted-{SORT_UNSORTED_TRIGGER_RUN_ID}",
        "NAMESPACE=demo-ns",
        f"ASSET_CONFIGMAP=ihv-sort-unsorted-assets-{SORT_UNSORTED_TRIGGER_RUN_ID}",
        "S3_BUCKET=demo-bucket",
        "CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted",
        "S3_OUTPUT_PREFIX=_manual",
        "POSTGRES_HOST=map-postgis",
        "POSTGRES_PORT=5432",
        "POSTGIS_SCHEMA=gis",
        "POSTGIS_BOUNDARY_TYPE=vineyard_block",
        "SORTER_IMAGE=demo-sorter:latest",
        "SAMPLE_DENSITY=7",
        "FOLDER_DENSITY=11",
        "NO_EXIFTOOL=1",
    ]
    kubectl_lines = read_lines(harness.logs_dir / "kubectl.log")
    assert kubectl_lines[0].startswith(
        f"-n demo-ns create configmap ihv-sort-unsorted-assets-{SORT_UNSORTED_TRIGGER_RUN_ID} "
    )
    assert kubectl_lines[1].startswith("-n demo-ns apply -f ")
    assert kubectl_lines[2] == (
        f"-n demo-ns get pods -l job-name=ihv-sort-unsorted-{SORT_UNSORTED_TRIGGER_RUN_ID} "
        "-o jsonpath={.items[0].metadata.name}"
    )
    assert kubectl_lines[3] == "-n demo-ns logs -f demo-pod --pod-running-timeout=10m"
    assert kubectl_lines[4] == (
        f"-n demo-ns get job ihv-sort-unsorted-{SORT_UNSORTED_TRIGGER_RUN_ID} -o wide"
    )


def test_trigger_sort_unsorted_job_can_patch_node_avoidance(
    tmp_path: Path,
) -> None:
    """Allow manual sorter retries to avoid nodes with known runtime problems."""
    harness = setup_sort_unsorted_trigger_harness(
        tmp_path,
        "trigger-avoid-logs",
        "trigger-avoid-bin",
    )
    manifest_log = harness.logs_dir / "manifest.yaml"
    write_sort_unsorted_trigger_kubectl(harness, manifest_log_env="MANIFEST_LOG")

    env = build_trigger_env(os.environ.copy(), harness)
    env.update(
        {
            "MANIFEST_LOG": str(manifest_log),
            "SORT_UNSORTED_AVOID_NODES": (
                "nrp-c17.nysernet.org, k8s-haosu-23.sdsc.optiputer.net"
            ),
        }
    )

    proc = subprocess.run(
        [
            "/bin/bash",
            str(harness.temp_repo / "scripts" / "trigger_sort_unsorted_job.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    rendered = manifest_log.read_text(encoding="utf-8")
    assert "kubernetes.io/hostname" in rendered
    assert "operator: NotIn" in rendered
    assert "nrp-c17.nysernet.org" in rendered
    assert "k8s-haosu-23.sdsc.optiputer.net" in rendered


def test_trigger_sort_unsorted_job_stops_when_configmap_stage_fails(
    tmp_path: Path,
) -> None:
    """Stop before rendering when the shared ConfigMap staging helper fails."""
    harness = setup_sort_unsorted_trigger_harness(
        tmp_path,
        "failed-trigger-logs",
        "failed-trigger-bin",
    )
    write_sort_unsorted_trigger_kubectl(harness, configmap_exit_code=9)

    env = build_trigger_env(os.environ.copy(), harness)

    proc = subprocess.run(
        [
            "/bin/bash",
            str(harness.temp_repo / "scripts" / "trigger_sort_unsorted_job.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.temp_repo,
        env=env,
    )

    assert proc.returncode == 1
    kubectl_lines = read_lines(harness.logs_dir / "kubectl.log")
    assert len(kubectl_lines) == 1
    assert kubectl_lines[0].startswith(
        f"-n demo-ns create configmap ihv-sort-unsorted-assets-{SORT_UNSORTED_TRIGGER_RUN_ID} "
    )
    assert (
        "--from-file=sort_unsorted_media_by_block.py="
        f"{harness.temp_repo / 'scripts' / 'ihv_sorter' / 'sort_unsorted_media_by_block.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv_sorter__dji_capture_keys.py="
        f"{harness.temp_repo / 'scripts' / 'ihv_sorter' / 'dji_capture_keys.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv_sorter__postgis_boundaries.py="
        f"{harness.temp_repo / 'scripts' / 'ihv_sorter' / 'postgis_boundaries.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv_sorter__kmz_source.py="
        f"{harness.temp_repo / 'scripts' / 'ihv_sorter' / 'kmz_source.py'}"
    ) not in kubectl_lines[0]
    assert (
        f"--from-file=scripts____init__.py={harness.temp_repo / 'scripts' / '__init__.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=scripts__s3_object_metadata.py="
        f"{harness.temp_repo / 'scripts' / 's3_object_metadata.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv__subprocess_helpers.py="
        f"{harness.temp_repo / 'mcp' / 'src' / 'ihv' / 'subprocess_helpers.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=GIS_scripts__coordinate_parsing.py="
        f"{harness.temp_repo / 'GIS' / 'scripts' / 'coordinate_parsing.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=GIS_scripts__text_normalization.py="
        f"{harness.temp_repo / 'GIS' / 'scripts' / 'text_normalization.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=map_ingestion__spatial_kml.py="
        f"{harness.temp_repo / 'map' / 'ingestion' / 'spatial_kml.py'}"
    ) in kubectl_lines[0]
    assert "--from-file=map_ingestion__dji_capture_keys.py=" not in kubectl_lines[0]
    assert (
        "--from-file=GIS_kmz__kml_tree_helpers.py="
        f"{harness.temp_repo / 'GIS' / 'kmz' / 'kml_tree_helpers.py'}"
    ) in kubectl_lines[0]
    assert not (harness.logs_dir / "render.log").exists()


def test_trigger_sort_unsorted_job_requires_kubectl(tmp_path: Path) -> None:
    """Fail fast with one stable error when kubectl is unavailable locally."""
    harness = setup_sort_unsorted_trigger_harness(
        tmp_path,
        "missing-kubectl-logs",
        "missing-kubectl-bin",
    )

    env = build_trigger_env(os.environ.copy(), harness)

    proc = subprocess.run(
        [
            "/bin/bash",
            str(harness.temp_repo / "scripts" / "trigger_sort_unsorted_job.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.temp_repo,
        env=env,
    )

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert proc.stderr.strip() == "Missing required command: kubectl"
    assert not (harness.logs_dir / "render.log").exists()
