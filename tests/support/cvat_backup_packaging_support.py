"""Render backup manifests with fake kubectl and project their code into local fixtures."""

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import yaml

from storage.recovery import cvat_backend_backup as backup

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


def render_backup_code(tmp_path, monkeypatch, script: str, *arguments: str):
    """Run a deploy script against a fake kubectl and return its applied documents."""
    commands = tmp_path / "bin"
    commands.mkdir()
    record = tmp_path / "applied.jsonl"
    kubectl = commands / "kubectl"
    kubectl.write_text(
        f"#!{sys.executable}\n"
        "import json,os,sys\nfrom pathlib import Path\n"
        "record=Path(os.environ['APPLY_RECORD'])\n"
        "target=os.environ.get('IHV_TEST_CONFIGMAP_MUTATION_TARGET')\n"
        "if target and not record.with_suffix('.edited').exists():\n"
        " path=Path(target)\n"
        " assert path.resolve().is_relative_to(record.parent.resolve())\n"
        " path.write_bytes(path.read_bytes()+b'\\n# fixture source edit\\n')\n"
        " record.with_suffix('.edited').touch()\n"
        "args=sys.argv[1:]\n"
        "if 'create' in args:\n"
        " data={}\n"
        " for arg in args:\n"
        "  if arg.startswith('--from-file='):\n"
        "   path=Path(arg.split('=',1)[1]); data[path.name]=path.read_text()\n"
        " name=args[args.index('configmap')+1]\n"
        " print(json.dumps({'metadata':{'name':name},'data':data}))\n"
        "else:\n"
        " with Path(os.environ['APPLY_RECORD']).open('a') as stream:\n"
        "  stream.write(json.dumps(sys.stdin.read())+'\\n')\n"
    )
    kubectl.chmod(0o755)
    monkeypatch.setenv("PATH", str(commands) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("APPLY_RECORD", str(record))
    result = subprocess.run(
        ["bash", str(ROOT / script), *arguments], capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
    return [
        item
        for line in record.read_text().splitlines()
        for item in yaml.safe_load_all(json.loads(line))
    ]


def project_backup_code(
    configmap: dict[str, Any], projection: dict[str, Any], mounted: Path
) -> None:
    """Write exactly the files projected by a code ConfigMap into one fixture root."""
    items = projection.get("items") or [{"key": key, "path": key} for key in configmap["data"]]
    for item in items:
        destination = mounted / item["path"]
        assert destination.resolve().is_relative_to(mounted.resolve())
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(configmap["data"][item["key"]])
