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
    build_script = (repo_root / "mcp" / "scripts" / "build_mcp_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    asset_owner = (repo_root / "scripts" / "failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )

    assert "COPY scripts/*.py /work/repo/scripts/" in dockerfile
    assert "import GIS.scripts.ugcs_route_points" in dockerfile
    assert "import GIS.scripts.xml_namespaces" in dockerfile
    assert "import scripts.numeric_values" in dockerfile
    assert "import scripts.text_values" in dockerfile
    assert "import scripts.time_helpers" in dockerfile
    assert "failure_logging_asset_paths.sh" in build_script
    assert "failure_logging_asset_paths" in build_script
    assert "scripts/json_helpers.py" in asset_owner
    assert "scripts/send_k8s_failure_alert.py" in asset_owner
    assert "psycopg2-binary>=2.9.12,<3" in dockerfile
    assert 'cp "${root}/scripts/s3_cli.py"' in build_script
    assert 'cp "${root}/scripts/numeric_values.py"' in build_script
    assert 'cp "${root}/scripts/text_values.py"' in build_script
    assert 'cp "${root}/scripts/time_helpers.py"' in build_script
    assert "COPY scripts/ihv_sorter/ /work/repo/scripts/ihv_sorter/" in dockerfile
    assert "COPY mcp/src/ihv/ /work/repo/ihv/" in dockerfile
    assert "COPY GIS/kmz/ /work/repo/GIS/kmz/" in dockerfile
    assert "test -f /work/repo/GIS/kmz/kml_tree_queries.py" in dockerfile
    assert "test -f /work/repo/GIS/kmz/kml_tree_mutations.py" in dockerfile
    assert "COPY map/__init__.py map/postgres_json.py /work/repo/map/" in dockerfile
    assert "COPY map/ingestion/ /work/repo/map/ingestion/" in dockerfile
    assert 'cp "${root}/map/postgres_json.py"' in build_script
    for template_name in ("sort-unsorted-job.yaml", "sort-unsorted-cronjob.yaml"):
        template = (repo_root / "mcp" / "k8s" / template_name).read_text(encoding="utf-8")
        assert "scripts.ihv_sorter.postgis_boundaries" not in template
        assert "--boundary-source" not in template
        assert "boundaries.kmz" not in template
        assert "GIS/BLOCKS" not in template
        assert "postgis_helper=" not in template
        assert 'python "${postgis_helper}"' not in template
        assert 'export PYTHONPATH="/work/repo${PYTHONPATH:+:${PYTHONPATH}}"' in template
        assert "python -m scripts.ihv_sorter.sort_unsorted_media_by_block" in template
        assert "__ASSET_CONFIGMAP__" not in template
        assert "sort-assets" not in template
        assert "/assets" not in template
        assert (
            "python /work/repo/scripts/ihv_sorter/"
            "sort_unsorted_media_by_block.py" not in template
        )
        assert "map-postgis-credentials" in template
        assert "S3_KMZ_PREFIX" not in template
        assert "archive.testzip()" not in template
        assert 'value: "900"' in template
        assert "backoffLimit: 1" in template


def test_sort_unsorted_launchers_use_the_image_and_manifest_owner() -> None:
    """The launchers must not restore mutable source staging beside the runtime image."""

    repo_root = Path(__file__).resolve().parents[1]
    common = (repo_root / "mcp" / "scripts" / "sort_unsorted_common.sh").read_text(
        encoding="utf-8"
    )
    manifest = (repo_root / "mcp" / "scripts" / "sort_unsorted_manifest.sh").read_text(
        encoding="utf-8"
    )

    for launcher in (
        repo_root / "scripts" / "trigger_sort_unsorted_job.sh",
        repo_root / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh",
    ):
        text = launcher.read_text(encoding="utf-8")
        assert "sort_unsorted_common.sh" in text
        assert "sort_unsorted_manifest.sh" in text
        assert "sort_unsorted_asset_configmap.sh" not in text
        assert "sort_unsorted_stage_assets" not in text
        assert "sort_unsorted_build_template_args" in text

    assert "ASSET_CONFIGMAP" not in common
    assert "sort_unsorted_apply_rendered_manifest()" not in common
    assert "sort_unsorted_build_template_args()" in manifest
    assert "ASSET_CONFIGMAP" not in manifest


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
        "S3_BUCKET=demo-bucket",
        "CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted",
        "S3_OUTPUT_PREFIX=_manual",
        "POSTGRES_HOST=map-postgis",
        "POSTGRES_PORT=5432",
        "POSTGIS_SCHEMA=gis",
        "SORTER_IMAGE=demo-sorter:latest",
        "SAMPLE_DENSITY=7",
        "FOLDER_DENSITY=11",
        "NO_EXIFTOOL=1",
        "S3_SECRET_NAME=demo-secret",
        "CRON_SCHEDULE=0 6 * * *",
        "CRON_TIME_ZONE=UTC",
    ]
    kubectl_lines = read_lines(logs_dir / "kubectl.log")
    assert kubectl_lines == [
        next(line for line in kubectl_lines if line.startswith("-n demo-ns apply -f "))
    ]
