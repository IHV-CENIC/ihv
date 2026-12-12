"""Keep context cleanup bounded when another writer recreates directory metadata."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from k8s.images import image_push_pipeline as pipeline
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("image_key", ["api", "sorter"])
@pytest.mark.parametrize("persistent", [False, True], ids=["transient", "persistent"])
def test_context_cleanup_handles_late_files_without_hiding_persistent_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, image_key: str, persistent: bool
) -> None:
    """Both builders retry a late-file race and reject persistent cleanup errors."""
    commands = tmp_path / "bin"
    commands.mkdir()
    kubectl = commands / "kubectl"
    write_executable(kubectl, "#!/bin/sh\necho 'Unexpected cluster call' >&2\nexit 99\n")
    real_rm = shutil.which("rm")
    assert real_rm
    monkeypatch.setenv("PATH", str(commands) + os.pathsep + os.environ["PATH"])
    scratch = tmp_path / "staging"
    scratch.mkdir()
    real_mktemp = shutil.which("mktemp")
    assert real_mktemp
    temporary = commands / "mktemp"
    write_executable(
        temporary,
        f"#!{sys.executable}\nimport os,sys\n"
        f"real={real_mktemp!r}\nargs=sys.argv[1:]\n"
        "if args==['-d']:\n"
        f" args=['-d',{str(scratch / 'context.XXXXXX')!r}]\n"
        "os.execv(real,[real,*args])\n",
    )
    expected = pipeline.prepare(
        ROOT, pipeline.IMAGES[image_key], tmp_path / "normal.tgz"
    ).inputs_sha256
    state = tmp_path / "cleanup.json"
    remover = commands / "rm"
    write_executable(
        remover,
        f"#!{sys.executable}\n"
        "import errno,json,os,shutil,sys\n"
        "from pathlib import Path\n"
        f"real_rm={real_rm!r}\nstate=Path({str(state)!r})\n"
        f"scratch=Path({str(scratch)!r})\nproject=Path({str(ROOT)!r})\n"
        f"persistent={persistent!r}\n"
        "args=sys.argv[1:]\n"
        "target=Path(args[-1]) if args else Path('/')\n"
        "owned=(target.parent==scratch or "
        "(target.parent==project/'tmp' and "
        "target.name.startswith('runtime-build-context.')))\n"
        "if args[:1]!=['-rf'] or len(args)!=2 or not owned:\n"
        " os.execv(real_rm,[real_rm,*args])\n"
        "previous=json.loads(state.read_text()) if state.exists() else {'attempts':0}\n"
        "attempt=previous['attempts']+1\n"
        "state.write_text(json.dumps({'attempts':attempt,'target':str(target)}))\n"
        "if attempt>1 and not persistent:\n"
        " os.execv(real_rm,[real_rm,*args])\n"
        "original=os.rmdir\n"
        "def late_file(path,*,dir_fd=None):\n"
        " if Path(path)==target:\n"
        "  (target/'.DS_Store').write_bytes(b'late directory metadata')\n"
        " return original(path,dir_fd=dir_fd)\n"
        "os.rmdir=late_file\n"
        "try:\n"
        " shutil.rmtree(target)\n"
        "except OSError as error:\n"
        " assert error.errno==errno.ENOTEMPTY,error\n"
        " print('late file: '+str(error),file=sys.stderr)\n"
        " raise SystemExit(1)\n",
    )
    try:
        if persistent:
            with pytest.raises(subprocess.CalledProcessError):
                pipeline.prepare(
                    ROOT, pipeline.IMAGES[image_key], tmp_path / "race.tgz"
                ).inputs_sha256
        else:
            assert (
                expected
                == pipeline.prepare(
                    ROOT, pipeline.IMAGES[image_key], tmp_path / "race.tgz"
                ).inputs_sha256
            )
        result = json.loads(state.read_text())
        assert result["attempts"] == 2
        stage = Path(result["target"])
        assert stage.exists() == persistent
        if persistent:
            assert [p.name for p in stage.iterdir()] == [".DS_Store"]
    finally:
        if state.exists():
            stage = Path(json.loads(state.read_text())["target"])
            assert stage.parent == scratch or (
                stage.parent == ROOT / "tmp"
                and stage.name.startswith("runtime-build-context.")
            )
            if stage.exists():
                shutil.rmtree(stage)


@pytest.mark.parametrize("status", [0, 17])
def test_context_cleanup_retains_submitter_exit_status(tmp_path: Path, status: int) -> None:
    """The shared EXIT cleanup removes its scratch tree and preserves the submitter result."""
    stage = tmp_path / "owned context"
    stage.mkdir()
    (stage / "input.txt").write_text("owned scratch")
    result = subprocess.run(
        [
            "bash",
            "-c",
            'set -e; source "$1"; owned="$2"; '
            "trap 'k8s_image_cleanup_context \"${owned}\"' EXIT; "
            'exit "$3"',
            "cleanup-status",
            str(ROOT / "k8s/images/k8s_image_build_common.sh"),
            str(stage),
            str(status),
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == status, result.stderr
    assert not stage.exists()
