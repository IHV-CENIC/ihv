"""Regression coverage for shared sort-unsorted shell launch helpers."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.python_pin_support import pip_packages
from tests.support.shell_script_test_support import read_lines, write_executable
from tests.support.sort_unsorted_launch_support import (
    PINNED_SORTER_IMAGE,
    REPO_ROOT,
    build_env,
    setup_sort_unsorted_repo,
)


def test_nightly_sorter_keeps_west_preference_with_optional_node_exclusion(
    tmp_path: Path,
) -> None:
    """An added hostname exclusion joins the North America term and keeps West preferred."""

    manifest = tmp_path / "sort-unsorted-cronjob.yaml"
    manifest.write_text(
        Path("ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["SORT_UNSORTED_AVOID_NODES"] = "test-node.example.org"
    proc = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'source "$1"; source "$2"; sort_unsorted_patch_rendered_manifest "$3"',
            "bash",
            "ingestion/deploy/sorter/scripts/sort_unsorted_common.sh",
            "ingestion/deploy/sorter/scripts/sort_unsorted_manifest.sh",
            str(manifest),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    pod = pod_spec_of(yaml.safe_load(manifest.read_text(encoding="utf-8")))
    affinity = pod["affinity"]["nodeAffinity"]
    assert affinity["preferredDuringSchedulingIgnoredDuringExecution"] == [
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
    assert affinity["requiredDuringSchedulingIgnoredDuringExecution"] == {
        "nodeSelectorTerms": [
            {
                "matchExpressions": [
                    {
                        "key": "kubernetes.io/hostname",
                        "operator": "NotIn",
                        "values": ["test-node.example.org"],
                    },
                    {
                        "key": "topology.kubernetes.io/region",
                        "operator": "In",
                        "values": ["us-west", "us-mountain", "us-central", "us-east"],
                    },
                ]
            }
        ]
    }


def test_sort_unsorted_templates_use_postgis_and_retry_failed_jobs() -> None:
    """Keep manual and nightly sorter templates on the live PostGIS source."""
    repo_root = Path(__file__).resolve().parents[3]
    dockerfile = (
        repo_root / "ingestion" / "deploy" / "sorter" / "k8s" / "Dockerfile.sort-unsorted"
    ).read_text(encoding="utf-8")
    build_script = (repo_root / "k8s/images/build_support_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    asset_owner = (repo_root / "k8s/failure_logging/failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )
    sorter_sources = set(
        (repo_root / "ingestion/deploy/sorter/k8s/sort-unsorted-sources.list")
        .read_text(encoding="utf-8")
        .splitlines()
    )

    assert "COPY common/ /work/repo/common/" in dockerfile
    assert "COPY k8s/ /work/repo/k8s/" in dockerfile
    # ``COPY common/`` carries the shared S3 and Postgres modules that the source list names.
    assert "COPY storage/" not in dockerfile
    assert "COPY map/" not in dockerfile
    assert {"common/s3/cli.py", "common/s3/object_metadata.py", "common/s3/uri.py"} <= (
        sorter_sources
    )
    # Block geometry comes from PostGIS, so the image stages no GIS command or KMZ tool.
    assert "COPY gis/" not in dockerfile
    assert "import GIS." not in dockerfile
    assert "import common.gis.xml_namespaces" in dockerfile
    assert "import common.values.numeric_values" in dockerfile
    assert "import common.values.text_values" in dockerfile
    assert "import common.values.time_helpers" in dockerfile
    assert "failure_logging_asset_paths.sh" in build_script
    assert "failure_logging_asset_paths" in build_script
    assert "common/io/json_helpers.py" in asset_owner
    assert "k8s/alerting/send_failure_alert.py" in asset_owner
    assert "psycopg2-binary" in pip_packages(
        "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    )
    # test_image_source_lists.py checks that the list names the import closure.
    assert {
        "common/values/numeric_values.py",
        "common/values/text_values.py",
        "common/values/time_helpers.py",
        "common/postgres/json_adapter.py",
    } <= sorter_sources
    assert "test -f /work/repo/common/io/subprocess_helpers.py" in dockerfile
    assert "COPY mcp/src/ihv/" not in dockerfile
    assert "test -f /work/repo/common/gis/kml_tree_queries.py" in dockerfile
    assert "COPY ingestion/ /work/repo/ingestion/" in dockerfile
    for template_name in ("sort-unsorted-job.yaml", "sort-unsorted-cronjob.yaml"):
        template = (
            repo_root / "ingestion" / "deploy" / "sorter" / "k8s" / template_name
        ).read_text(encoding="utf-8")
        assert "ingestion.spatial.postgis_boundaries" not in template
        assert "--boundary-source" not in template
        assert "boundaries.kmz" not in template
        assert "GIS/BLOCKS" not in template
        assert "postgis_helper=" not in template
        assert 'python "${postgis_helper}"' not in template
        assert "python -m ingestion.sorter.sort_unsorted_media_by_block" in template
        assert "__ASSET_CONFIGMAP__" not in template
        assert "sort-assets" not in template
        assert "/assets" not in template
        assert (
            "python /work/repo/ingestion/sorter/"
            "sort_unsorted_media_by_block.py" not in template
        )
        assert "map-postgis-credentials" in template
        assert "S3_KMZ_PREFIX" not in template
        assert "archive.testzip()" not in template
        assert 'value: "900"' in template
        assert "backoffLimit: 1" in template


def test_sort_unsorted_launchers_use_the_image_and_manifest_owner() -> None:
    """The launchers must not restore mutable source staging beside the runtime image."""

    repo_root = Path(__file__).resolve().parents[3]
    common = (
        repo_root / "ingestion" / "deploy" / "sorter" / "scripts" / "sort_unsorted_common.sh"
    ).read_text(encoding="utf-8")
    manifest = (
        repo_root / "ingestion" / "deploy" / "sorter" / "scripts" / "sort_unsorted_manifest.sh"
    ).read_text(encoding="utf-8")

    for launcher in (
        repo_root / "ingestion/deploy/scripts/trigger_sort_unsorted_job.sh",
        repo_root
        / "ingestion"
        / "deploy"
        / "sorter"
        / "scripts"
        / "install_sort_unsorted_cronjob.sh",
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
            str(
                temp_repo
                / "ingestion"
                / "deploy"
                / "sorter"
                / "scripts"
                / "install_sort_unsorted_cronjob.sh"
            ),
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
    template = temp_repo / "ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml"
    assert read_lines(logs_dir / "render.log") == [
        f"template={template}",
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


def _run_installer_without_sorter_image(
    tmp_path: Path,
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run the CronJob installer with no caller SORTER_IMAGE and a logging kubectl."""
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "logs"
    fake_bin = tmp_path / "bin"
    logs_dir.mkdir()
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        '#!/usr/bin/env bash\nprintf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n',
    )
    env = build_env(os.environ.copy(), logs_dir)
    env.pop("SORTER_IMAGE")
    env["PATH"] = f"{fake_bin}:/usr/bin:/bin"
    proc = subprocess.run(
        [
            "/bin/bash",
            str(
                temp_repo / "ingestion/deploy/sorter/scripts/install_sort_unsorted_cronjob.sh"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )
    return proc, logs_dir


def test_installer_defaults_to_the_checked_in_sorter_pin(tmp_path: Path) -> None:
    """Without a caller value, the CronJob gets the launcher default image.

    The harness sets ``SORT_UNSORTED_DEFAULT_IMAGE`` in its copy to a test digest.
    """
    proc, logs_dir = _run_installer_without_sorter_image(tmp_path)

    assert proc.returncode == 0, proc.stderr
    assert f"SORTER_IMAGE={PINNED_SORTER_IMAGE}" in read_lines(logs_dir / "render.log")
    assert f"Image: {PINNED_SORTER_IMAGE}" in proc.stdout


def test_checked_in_sorter_default_is_one_immutable_digest() -> None:
    """The launcher default names the sorter repository by digest, in one line.

    The launcher folder is outside every build context, so a pin edit rebuilds no image.
    """
    common = REPO_ROOT / "ingestion/deploy/sorter/scripts/sort_unsorted_common.sh"
    defaults = re.findall(
        r'^SORT_UNSORTED_DEFAULT_IMAGE="(.*)"$', common.read_text(encoding="utf-8"), re.M
    )
    assert len(defaults) == 1
    assert_pinned(defaults[0], OUR_REGISTRY + "ihv-sort-unsorted")
