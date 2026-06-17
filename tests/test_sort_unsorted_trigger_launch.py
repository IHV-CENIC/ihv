"""Regression coverage for the manual sort-unsorted Job trigger."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable
from sort_unsorted_launch_support import build_env, read_lines, setup_sort_unsorted_repo


def test_trigger_sort_unsorted_job_uses_shared_render_apply_helper(
    tmp_path: Path,
) -> None:
    """Keep the manual sorter Job trigger on the shared sorter render/apply helper."""
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "trigger-logs"
    fake_bin = tmp_path / "trigger-bin"
    logs_dir.mkdir()
    fake_bin.mkdir()

    write_executable(
        fake_bin / "date",
        "#!/usr/bin/env bash\nprintf '20260529112233\\n'\n",
    )
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['KUBECTL_LOG'], 'a', encoding='utf-8') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        "if args[:4] == ['-n', 'demo-ns', 'create', 'configmap']:\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['-n', 'demo-ns', 'apply', '-f']:\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['-n', 'demo-ns', 'get'] and args[3] == 'pods':\n"
        "    print('demo-pod')\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == ['-n', 'demo-ns', 'logs', '-f', 'demo-pod']:\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == ['-n', 'demo-ns', 'get', 'job', 'ihv-sort-unsorted-20260529112233']:\n"
        "    print('NAME COMPLETIONS')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    env = build_env(os.environ.copy(), logs_dir)
    env.update({"PATH": f"{fake_bin}:/usr/bin:/bin"})

    proc = subprocess.run(
        ["/bin/bash", str(temp_repo / "scripts" / "trigger_sort_unsorted_job.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert "Creating Job ihv-sort-unsorted-20260529112233" in proc.stdout
    assert "Streaming logs from pod demo-pod" in proc.stdout
    assert read_lines(logs_dir / "render.log") == [
        f"template={temp_repo / 'mcp' / 'k8s' / 'sort-unsorted-job.yaml'}",
        "JOB_NAME=ihv-sort-unsorted-20260529112233",
        "NAMESPACE=demo-ns",
        "ASSET_CONFIGMAP=ihv-sort-unsorted-assets-20260529112233",
        "S3_BUCKET=demo-bucket",
        "CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted",
        "S3_OUTPUT_PREFIX=_manual",
        "S3_KMZ_PREFIX=IHV_UPLOAD/GIS/IHV",
        "SORTER_IMAGE=demo-sorter:latest",
        "SAMPLE_DENSITY=7",
        "FOLDER_DENSITY=11",
        "NO_EXIFTOOL=1",
    ]
    kubectl_lines = read_lines(logs_dir / "kubectl.log")
    assert kubectl_lines[0].startswith(
        "-n demo-ns create configmap ihv-sort-unsorted-assets-20260529112233 "
    )
    assert kubectl_lines[1].startswith("-n demo-ns apply -f ")
    assert kubectl_lines[2] == (
        "-n demo-ns get pods -l job-name=ihv-sort-unsorted-20260529112233 "
        "-o jsonpath={.items[0].metadata.name}"
    )
    assert kubectl_lines[3] == "-n demo-ns logs -f demo-pod --pod-running-timeout=10m"
    assert kubectl_lines[4] == ("-n demo-ns get job ihv-sort-unsorted-20260529112233 -o wide")


def test_trigger_sort_unsorted_job_can_patch_node_avoidance(
    tmp_path: Path,
) -> None:
    """Allow manual sorter retries to avoid nodes with known runtime problems."""
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "trigger-avoid-logs"
    fake_bin = tmp_path / "trigger-avoid-bin"
    manifest_log = logs_dir / "manifest.yaml"
    logs_dir.mkdir()
    fake_bin.mkdir()

    write_executable(
        fake_bin / "date",
        "#!/usr/bin/env bash\nprintf '20260529112233\\n'\n",
    )
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import pathlib\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['KUBECTL_LOG'], 'a', encoding='utf-8') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        "if args[:4] == ['-n', 'demo-ns', 'create', 'configmap']:\n"
        "    raise SystemExit(0)\n"
        "if args[:4] == ['-n', 'demo-ns', 'apply', '-f']:\n"
        "    pathlib.Path(os.environ['MANIFEST_LOG']).write_text(\n"
        "        pathlib.Path(args[4]).read_text(encoding='utf-8'),\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "    raise SystemExit(0)\n"
        "if args[:3] == ['-n', 'demo-ns', 'get'] and args[3] == 'pods':\n"
        "    print('demo-pod')\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == ['-n', 'demo-ns', 'logs', '-f', 'demo-pod']:\n"
        "    raise SystemExit(0)\n"
        "if args[:5] == ['-n', 'demo-ns', 'get', 'job', 'ihv-sort-unsorted-20260529112233']:\n"
        "    print('NAME COMPLETIONS')\n"
        "    raise SystemExit(0)\n"
        "print(f'unhandled kubectl args: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    env = build_env(os.environ.copy(), logs_dir)
    env.update(
        {
            "MANIFEST_LOG": str(manifest_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "SORT_UNSORTED_AVOID_NODES": (
                "nrp-c17.nysernet.org, k8s-haosu-23.sdsc.optiputer.net"
            ),
        }
    )

    proc = subprocess.run(
        ["/bin/bash", str(temp_repo / "scripts" / "trigger_sort_unsorted_job.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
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
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "failed-trigger-logs"
    fake_bin = tmp_path / "failed-trigger-bin"
    logs_dir.mkdir()
    fake_bin.mkdir()

    write_executable(
        fake_bin / "date",
        "#!/usr/bin/env bash\nprintf '20260529112233\\n'\n",
    )
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['KUBECTL_LOG'], 'a', encoding='utf-8') as log:\n"
        "    log.write(' '.join(args) + '\\n')\n"
        "if args[:4] == ['-n', 'demo-ns', 'create', 'configmap']:\n"
        "    raise SystemExit(9)\n"
        "print(f'unexpected kubectl args after configmap failure: {args}', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
    )

    env = build_env(os.environ.copy(), logs_dir)
    env.update({"PATH": f"{fake_bin}:/usr/bin:/bin"})

    proc = subprocess.run(
        ["/bin/bash", str(temp_repo / "scripts" / "trigger_sort_unsorted_job.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 1
    kubectl_lines = read_lines(logs_dir / "kubectl.log")
    assert len(kubectl_lines) == 1
    assert kubectl_lines[0].startswith(
        "-n demo-ns create configmap ihv-sort-unsorted-assets-20260529112233 "
    )
    assert (
        "--from-file=sort_unsorted_media_by_block.py="
        f"{temp_repo / 'scripts' / 'ihv_sorter' / 'sort_unsorted_media_by_block.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv_sorter__kmz_source.py="
        f"{temp_repo / 'scripts' / 'ihv_sorter' / 'kmz_source.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=ihv__subprocess_helpers.py="
        f"{temp_repo / 'mcp' / 'src' / 'ihv' / 'subprocess_helpers.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=GIS_scripts__coordinate_parsing.py="
        f"{temp_repo / 'GIS' / 'scripts' / 'coordinate_parsing.py'}"
    ) in kubectl_lines[0]
    assert (
        "--from-file=GIS_scripts__text_normalization.py="
        f"{temp_repo / 'GIS' / 'scripts' / 'text_normalization.py'}"
    ) in kubectl_lines[0]
    assert not (logs_dir / "render.log").exists()


def test_trigger_sort_unsorted_job_requires_kubectl(tmp_path: Path) -> None:
    """Fail fast with one stable error when kubectl is unavailable locally."""
    temp_repo = setup_sort_unsorted_repo(tmp_path)
    logs_dir = tmp_path / "missing-kubectl-logs"
    fake_bin = tmp_path / "missing-kubectl-bin"
    logs_dir.mkdir()
    fake_bin.mkdir()

    write_executable(
        fake_bin / "date",
        "#!/usr/bin/env bash\nprintf '20260529112233\\n'\n",
    )

    env = build_env(os.environ.copy(), logs_dir)
    env.update({"PATH": f"{fake_bin}:/usr/bin:/bin"})

    proc = subprocess.run(
        ["/bin/bash", str(temp_repo / "scripts" / "trigger_sort_unsorted_job.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 1
    assert proc.stdout == ""
    assert proc.stderr.strip() == "Missing required command: kubectl"
    assert not (logs_dir / "render.log").exists()
