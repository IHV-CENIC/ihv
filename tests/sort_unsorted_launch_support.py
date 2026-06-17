"""Shared fixtures for sort-unsorted shell launcher regression tests."""

from __future__ import annotations

from pathlib import Path

from shell_script_test_support import copy_executable, write_executable

REPO_ROOT = Path(__file__).resolve().parents[1]


def read_lines(path: Path) -> list[str]:
    """Return the file content split into lines."""
    return path.read_text(encoding="utf-8").splitlines()


def setup_sort_unsorted_repo(tmp_path: Path) -> Path:
    """Stage the minimal repo layout needed by the sort-unsorted wrapper scripts."""
    temp_repo = tmp_path / "repo"
    for relative_dir in (
        "mcp/scripts",
        "mcp/src/ihv",
        "mcp/k8s",
        "GIS/scripts",
        "scripts",
        "scripts/ihv_sorter",
        "splat/scripts",
    ):
        (temp_repo / relative_dir).mkdir(parents=True, exist_ok=True)

    copy_executable(
        REPO_ROOT / "mcp" / "scripts" / "sort_unsorted_common.sh",
        temp_repo / "mcp" / "scripts" / "sort_unsorted_common.sh",
    )
    copy_executable(
        REPO_ROOT / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh",
        temp_repo / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh",
    )
    copy_executable(
        REPO_ROOT / "scripts" / "trigger_sort_unsorted_job.sh",
        temp_repo / "scripts" / "trigger_sort_unsorted_job.sh",
    )

    (temp_repo / "mcp" / "k8s" / "sort-unsorted-cronjob.yaml").write_text(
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
    (temp_repo / "mcp" / "k8s" / "sort-unsorted-job.yaml").write_text(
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
    (temp_repo / "scripts" / "ihv_sorter" / "sort_unsorted_media_by_block.py").write_text(
        "#!/usr/bin/env python3\nprint('sorter')\n",
        encoding="utf-8",
    )
    (temp_repo / "scripts" / "ihv_sorter" / "kmz_source.py").write_text(
        "#!/usr/bin/env python3\nprint('kmz helper')\n",
        encoding="utf-8",
    )
    (temp_repo / "mcp" / "src" / "ihv" / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )
    (temp_repo / "mcp" / "src" / "ihv" / "subprocess_helpers.py").write_text(
        "def run_text_command(*args, **kwargs):\n    raise NotImplementedError\n",
        encoding="utf-8",
    )
    (temp_repo / "GIS" / "scripts" / "coordinate_parsing.py").write_text(
        "def parse_kml_coordinate_points(*args, **kwargs):\n    return []\n",
        encoding="utf-8",
    )
    (temp_repo / "GIS" / "scripts" / "text_normalization.py").write_text(
        "def normalize_text(value):\n    return str(value or '')\n",
        encoding="utf-8",
    )
    write_executable(
        temp_repo / "splat" / "scripts" / "common.sh",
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
            "S3_KMZ_PREFIX": "IHV_UPLOAD/GIS/IHV",
            "SORTER_IMAGE": "demo-sorter:latest",
            "SAMPLE_DENSITY": "7",
            "FOLDER_DENSITY": "11",
            "NO_EXIFTOOL": "1",
        }
    )
    return env
