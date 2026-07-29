"""Regression coverage for shared sort-unsorted shell launch helpers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import read_lines, write_executable
from sort_unsorted_launch_support import build_env, setup_sort_unsorted_repo


def test_sort_unsorted_templates_use_postgis_and_retry_failed_jobs() -> None:
    """Keep manual and nightly sorter templates on the live PostGIS source."""
    repo_root = Path(__file__).resolve().parents[1]
    dockerfile = (repo_root / "mcp" / "Dockerfile.sort-unsorted").read_text(encoding="utf-8")
    assert "psycopg2-binary>=2.9.9,<3" in dockerfile
    for template_name in ("sort-unsorted-job.yaml", "sort-unsorted-cronjob.yaml"):
        template = (repo_root / "mcp" / "k8s" / template_name).read_text(encoding="utf-8")
        assert (
            "python -m scripts.ihv_sorter.postgis_boundaries export "
            "--output-kmz /work/boundaries.kmz"
        ) in template
        assert "--boundary-source /work/boundaries.kmz" in template
        assert "GIS/BLOCKS" not in template
        assert "postgis_helper=" not in template
        assert 'python "${postgis_helper}"' not in template
        assert 'export PYTHONPATH="/work/repo${PYTHONPATH:+:${PYTHONPATH}}"' in template
        assert "python -m scripts.ihv_sorter.sort_unsorted_media_by_block" in template
        assert (
            "python /work/repo/scripts/ihv_sorter/"
            "sort_unsorted_media_by_block.py" not in template
        )
        assert "map-postgis-credentials" in template
        assert "S3_KMZ_PREFIX" not in template
        assert "archive.testzip()" not in template
        assert 'value: "900"' in template
        assert "backoffLimit: 1" in template


def test_sort_unsorted_launchers_source_direct_asset_and_manifest_owners() -> None:
    """Prevent ConfigMap staging and manifest deployment from returning to one shared facade.

    The manual Job trigger and CronJob installer must source each direct helper owner.
    """

    repo_root = Path(__file__).resolve().parents[1]
    common = (repo_root / "mcp" / "scripts" / "sort_unsorted_common.sh").read_text(
        encoding="utf-8"
    )
    asset_configmap = (
        repo_root / "mcp" / "scripts" / "sort_unsorted_asset_configmap.sh"
    ).read_text(encoding="utf-8")
    manifest = (repo_root / "mcp" / "scripts" / "sort_unsorted_manifest.sh").read_text(
        encoding="utf-8"
    )

    for launcher in (
        repo_root / "scripts" / "trigger_sort_unsorted_job.sh",
        repo_root / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh",
    ):
        text = launcher.read_text(encoding="utf-8")
        assert "sort_unsorted_common.sh" in text
        assert "sort_unsorted_asset_configmap.sh" in text
        assert "sort_unsorted_manifest.sh" in text
        assert "sort_unsorted_prepare_manifest_assets" not in text
        assert "sort_unsorted_stage_assets" in text
        assert "sort_unsorted_build_template_args" in text

    assert "sort_unsorted_stage_assets()" not in common
    assert "sort_unsorted_apply_rendered_manifest()" not in common
    assert "sort_unsorted_stage_assets()" in asset_configmap
    assert "sort_unsorted_apply_rendered_manifest()" not in asset_configmap
    assert "sort_unsorted_build_template_args()" in manifest
    assert "sort_unsorted_stage_configmap()" not in manifest


def test_install_sort_unsorted_cronjob_uses_shared_render_apply_helper(
    tmp_path: Path,
) -> None:
    """Keep the CronJob installer on the shared sorter render/apply helper."""
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "install-logs"
    fake_bin = tmp_path / "install-bin"
    logs_dir.mkdir()
    fake_bin.mkdir()

    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['KUBECTL_LOG'], 'a', encoding='utf-8') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        "if args[:4] == ['-n', 'demo-ns', 'create', 'configmap']:\n"
        "    print('kind: ConfigMap')\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['apply', '-f', '-']:\n"
        "    sys.stdin.read()\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['-n', 'demo-ns', 'apply', '-f']:\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    env = build_env(os.environ.copy(), logs_dir)
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "CRONJOB_NAME": "demo-nightly",
            "ASSET_CONFIGMAP": "demo-assets",
            "S3_SECRET_NAME": "demo-secret",
            "CRON_SCHEDULE": "0 6 * * *",
            "CRON_TIME_ZONE": "UTC",
        }
    )

    proc = subprocess.run(
        [
            "/bin/bash",
            str(temp_repo / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert "Installed CronJob: demo-nightly" in proc.stdout
    assert "Schedule: 0 6 * * * (UTC)" in proc.stdout
    assert read_lines(logs_dir / "render.log") == [
        f"template={temp_repo / 'mcp' / 'k8s' / 'sort-unsorted-cronjob.yaml'}",
        "CRONJOB_NAME=demo-nightly",
        "NAMESPACE=demo-ns",
        "ASSET_CONFIGMAP=demo-assets",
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
        "S3_SECRET_NAME=demo-secret",
        "CRON_SCHEDULE=0 6 * * *",
        "CRON_TIME_ZONE=UTC",
    ]
    kubectl_lines = read_lines(logs_dir / "kubectl.log")
    create_line = next(
        line
        for line in kubectl_lines
        if line.startswith("-n demo-ns create configmap demo-assets ")
    )
    assert "--dry-run=client -o yaml" in create_line
    assert "--from-file=sort_unsorted_media_by_block.py=" in create_line
    assert "--from-file=ihv_sorter__dji_capture_keys.py=" in create_line
    assert "--from-file=ihv_sorter__postgis_boundaries.py=" in create_line
    assert "--from-file=ihv_sorter__kmz_source.py=" not in create_line
    assert "--from-file=scripts____init__.py=" in create_line
    assert "--from-file=scripts__s3_object_metadata.py=" in create_line
    assert "--from-file=ihv__subprocess_helpers.py=" in create_line
    assert "--from-file=GIS_scripts__coordinate_parsing.py=" in create_line
    assert "--from-file=GIS_scripts__text_normalization.py=" in create_line
    assert "--from-file=map_ingestion__dji_capture_keys.py=" not in create_line
    assert "--from-file=map_ingestion__spatial_kml.py=" in create_line
    assert "--from-file=GIS_kmz__kml_tree_helpers.py=" in create_line
    assert any(line.startswith("-n demo-ns replace -f ") for line in kubectl_lines)
    assert any(line.startswith("-n demo-ns apply -f ") for line in kubectl_lines)
