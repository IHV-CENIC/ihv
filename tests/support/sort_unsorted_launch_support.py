"""Shared fixtures for sort-unsorted shell launcher regression tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tests.support.shell_script_test_support import copy_executable, write_executable

REPO_ROOT = Path(__file__).resolve().parents[2]
SORT_UNSORTED_TRIGGER_RUN_ID = "20260529112233"
PINNED_SORTER_IMAGE = "registry.example/ihv-sort-unsorted@sha256:" + "e" * 64


@dataclass(frozen=True)
class SortUnsortedHarness:
    """Paths staged for one sort-unsorted shell launcher test."""

    temp_repo: Path
    logs_dir: Path
    fake_bin: Path


def setup_sort_unsorted_repo(tmp_path: Path) -> Path:
    """Stage the minimal repo layout needed by the sort-unsorted wrapper scripts."""
    temp_repo = tmp_path / "repo"
    for relative_dir in (
        "ingestion/deploy/sorter/scripts",
        "ingestion/deploy/scripts",
        "ingestion/spatial",
        "ingestion/commands",
        "common/config",
        "common/io",
        "common/values",
        "common/s3",
        "k8s/jobs",
        "k8s/failure_logging",
        "k8s/runtime",
        "dev/install",
        "ingestion/deploy/sorter/k8s",
        "common/gis",
        "ingestion",
        "common",
        "storage",
        "k8s",
        "dev",
        "ingestion/sorter",
        "splat/scripts",
    ):
        (temp_repo / relative_dir).mkdir(parents=True, exist_ok=True)

    copy_executable(
        REPO_ROOT / "ingestion" / "deploy" / "sorter" / "scripts" / "sort_unsorted_common.sh",
        temp_repo / "ingestion" / "deploy" / "sorter" / "scripts" / "sort_unsorted_common.sh",
    )
    copy_executable(
        REPO_ROOT
        / "ingestion"
        / "deploy"
        / "sorter"
        / "scripts"
        / "sort_unsorted_manifest.sh",
        temp_repo
        / "ingestion"
        / "deploy"
        / "sorter"
        / "scripts"
        / "sort_unsorted_manifest.sh",
    )
    copy_executable(
        REPO_ROOT
        / "ingestion"
        / "deploy"
        / "sorter"
        / "scripts"
        / "install_sort_unsorted_cronjob.sh",
        temp_repo
        / "ingestion"
        / "deploy"
        / "sorter"
        / "scripts"
        / "install_sort_unsorted_cronjob.sh",
    )
    copy_executable(
        REPO_ROOT / "ingestion/deploy/scripts/trigger_sort_unsorted_job.sh",
        temp_repo / "ingestion/deploy/scripts/trigger_sort_unsorted_job.sh",
    )
    copy_executable(
        REPO_ROOT / "ingestion/deploy/scripts/runtime_image_pins.sh",
        temp_repo / "ingestion/deploy/scripts/runtime_image_pins.sh",
    )
    (temp_repo / "ingestion/deploy").mkdir(parents=True, exist_ok=True)
    (temp_repo / "ingestion/deploy/runtime-images.env").write_text(
        f"export SORTER_IMAGE={PINNED_SORTER_IMAGE}\n", encoding="utf-8"
    )

    (
        temp_repo / "ingestion" / "deploy" / "sorter" / "k8s" / "sort-unsorted-cronjob.yaml"
    ).write_text(
        "kind: CronJob\n"
        "metadata:\n"
        "  name: __CRONJOB_NAME__\n"
        "spec:\n"
        "  jobTemplate:\n"
        "    spec:\n"
        "      template:\n"
        "        spec:\n"
        "          nodeSelector:\n"
        "            kubernetes.io/arch: amd64\n",
        encoding="utf-8",
    )
    (
        temp_repo / "ingestion" / "deploy" / "sorter" / "k8s" / "sort-unsorted-job.yaml"
    ).write_text(
        "kind: Job\n"
        "metadata:\n"
        "  name: __JOB_NAME__\n"
        "spec:\n"
        "  template:\n"
        "    spec:\n"
        "      nodeSelector:\n"
        "        kubernetes.io/arch: amd64\n",
        encoding="utf-8",
    )
    (temp_repo / "ingestion/sorter/sort_unsorted_media_by_block.py").write_text(
        "#!/usr/bin/env python3\nprint('sorter')\n",
        encoding="utf-8",
    )
    (temp_repo / "ingestion/spatial/postgis_boundaries.py").write_text(
        "#!/usr/bin/env python3\nprint('postgis helper')\n",
        encoding="utf-8",
    )
    (temp_repo / "ingestion/sorter/dji_capture_keys.py").write_text(
        "def dji_capture_key(name):\n    return str(name)\n",
        encoding="utf-8",
    )
    (temp_repo / "common/config/__init__.py").write_text("", encoding="utf-8")
    (temp_repo / "common/s3/object_metadata.py").write_text(
        "def normalize_s3_etag(value):\n    return str(value or '').strip('\"')\n",
        encoding="utf-8",
    )
    (temp_repo / "common/values/text_values.py").write_text(
        "def collapsed_text(value):\n"
        "    return ' '.join(str(value).strip().split()) if value is not None else ''\n",
        encoding="utf-8",
    )
    (temp_repo / "common/io/subprocess_helpers.py").write_text(
        "def run_text_command(*args, **kwargs):\n    raise NotImplementedError\n",
        encoding="utf-8",
    )
    (temp_repo / "common" / "gis" / "coordinate_parsing.py").write_text(
        "def parse_kml_coordinate_points(*args, **kwargs):\n    return []\n",
        encoding="utf-8",
    )
    (temp_repo / "common" / "gis" / "kml_tree_queries.py").write_text(
        "def coordinate_rings_from_element(*args, **kwargs):\n    return []\n",
        encoding="utf-8",
    )
    (temp_repo / "ingestion/commands/__init__.py").write_text(
        "",
        encoding="utf-8",
    )
    (temp_repo / "ingestion/spatial/spatial_kml.py").write_text(
        "def parse_kml_polygons(*args, **kwargs):\n    return {}\n",
        encoding="utf-8",
    )
    write_executable(
        temp_repo / "k8s" / "jobs" / "manifest_rendering.sh",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "render_placeholder_template() {\n"
        '  local template_path="$1"\n'
        "  shift\n"
        '  printf \'template=%s\\n\' "$template_path" >>"$RENDER_LOG"\n'
        "  while [[ $# -gt 0 ]]; do\n"
        '    printf \'%s=%s\\n\' "$1" "$2" >>"$RENDER_LOG"\n'
        "    shift 2\n"
        "  done\n"
        '  cat "$template_path"\n'
        "}\n",
    )
    return temp_repo


def setup_sort_unsorted_trigger_harness(
    tmp_path: Path,
    logs_dir_name: str,
    fake_bin_name: str,
) -> SortUnsortedHarness:
    """Stage the shared manual trigger repo, log paths, fake bin, and fixed run ID."""
    harness = SortUnsortedHarness(
        temp_repo=setup_sort_unsorted_repo(tmp_path),
        logs_dir=tmp_path / logs_dir_name,
        fake_bin=tmp_path / fake_bin_name,
    )
    harness.logs_dir.mkdir()
    harness.fake_bin.mkdir()
    write_executable(
        harness.fake_bin / "date",
        f"#!/usr/bin/env bash\nprintf '{SORT_UNSORTED_TRIGGER_RUN_ID}\\n'\n",
    )
    return harness


def build_env(base_env: dict[str, str], logs_dir: Path) -> dict[str, str]:
    """Build the shared environment for the sort-unsorted wrapper regressions."""
    env = base_env.copy()
    env.update(
        {
            "NAMESPACE": "demo-ns",
            "KUBECTL_LOG": str(logs_dir / "kubectl.log"),
            "RENDER_LOG": str(logs_dir / "render.log"),
            "S3_BUCKET": "demo-bucket",
            "CEPHFS_SOURCE_PATH": "IHV_UPLOAD/_unsorted",
            "S3_OUTPUT_PREFIX": "_manual",
            "POSTGRES_HOST": "map-postgis",
            "POSTGRES_PORT": "5432",
            "POSTGIS_SCHEMA": "gis",
            "SORTER_IMAGE": "demo-sorter:latest",
            "SAMPLE_DENSITY": "7",
            "FOLDER_DENSITY": "11",
            "NO_EXIFTOOL": "1",
        }
    )
    return env


def build_trigger_env(
    base_env: dict[str, str],
    harness: SortUnsortedHarness,
) -> dict[str, str]:
    """Build the shared environment for manual sort-unsorted trigger tests."""
    env = build_env(base_env, harness.logs_dir)
    env.update({"PATH": f"{harness.fake_bin}:/usr/bin:/bin"})
    return env


def write_sort_unsorted_trigger_kubectl(
    harness: SortUnsortedHarness,
    *,
    manifest_log_env: str | None = None,
    apply_exit_code: int = 0,
) -> None:
    """Write the kubectl fake used by manual sort-unsorted trigger regressions."""
    apply_block = f"    raise SystemExit({apply_exit_code})\n"
    if manifest_log_env and not apply_exit_code:
        apply_block = (
            f"    pathlib.Path(os.environ[{manifest_log_env!r}]).write_text(\n"
            "        pathlib.Path(args[4]).read_text(encoding='utf-8'),\n"
            "        encoding='utf-8',\n"
            "    )\n"
            "    raise SystemExit(0)\n"
        )
    command_handlers = (
        "if args[:4] == ['-n', 'demo-ns', 'apply', '-f']:\n"
        f"{apply_block}"
        "if args[:3] == ['-n', 'demo-ns', 'get'] and args[3] == 'pods':\n"
        "    print('demo-pod')\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == ['-n', 'demo-ns', 'logs', '-f', 'demo-pod']:\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == [\n"
        "    '-n',\n"
        "    'demo-ns',\n"
        "    'get',\n"
        "    'job',\n"
        f"    'ihv-sort-unsorted-{SORT_UNSORTED_TRIGGER_RUN_ID}',\n"
        "]:\n"
        "    print('NAME COMPLETIONS')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n"
    )

    write_executable(
        harness.fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import pathlib\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['KUBECTL_LOG'], 'a', encoding='utf-8') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        f"{command_handlers}",
    )
