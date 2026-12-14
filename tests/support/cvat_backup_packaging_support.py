"""Render backup manifests with fake kubectl and create an archive fixture."""

import os
from pathlib import Path
import subprocess
import sys

from storage.recovery.protection import cvat_backend_backup as backup
from tests.support.k8s_manifest_support import manifest_documents
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[2]


def source_tree(root: Path) -> Path:
    """Create the stable backend tree shared by archive and packaged CLI checks."""
    source = root / "source"
    source.mkdir()
    for name in backup.ROOTS:
        (source / name).mkdir()
    (source / "data" / "frame.jpg").write_bytes(b"verified image")
    (source / "keys" / "secret.key").write_bytes(b"private material")
    (source / "data" / "empty").mkdir()
    (source / "keys" / "secret.key").chmod(0o600)
    return source


def render_backup_jobs(tmp_path, monkeypatch, script: str, *arguments: str):
    """Run a deploy script against a fake kubectl and return its applied documents."""
    commands = tmp_path / "bin"
    commands.mkdir()
    record = tmp_path / "applied.yaml"
    kubectl = commands / "kubectl"
    write_executable(
        kubectl,
        f"#!{sys.executable}\n"
        "import os,sys\nfrom pathlib import Path\n"
        "record=Path(os.environ['APPLY_RECORD'])\n"
        # apply_keeping_suspend.sh looks up the live CronJob first. Report none, as on a
        # first install.
        "if sys.argv[1]=='-n' and sys.argv[3:5]==['get','cronjob']: sys.exit(0)\n"
        "assert sys.argv[1:]==['apply','-f','-']\n"
        "record.write_text(sys.stdin.read())\n",
    )
    monkeypatch.setenv("PATH", str(commands) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("APPLY_RECORD", str(record))
    result = subprocess.run(
        ["bash", str(ROOT / script), *arguments], capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
    return manifest_documents(record)
