"""Execute the East copy script against a source that changes during transfer."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("change_after_receipt", [False, True])
def test_east_copy_reconciles_report_race_without_publishing_bad_receipt(
    tmp_path: Path, change_after_receipt: bool
) -> None:
    """Recover the observed race and keep success unpublished if the source changes again."""

    source = tmp_path / "source"
    backup = tmp_path / "backup"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    required = (
        "map-ingestion-west/reports",
        "map-ingestion-west/dagster-storage",
        "map-ingestion/reports",
        "map-ingestion/cache",
        "map-ingestion/compute-logs",
    )
    for directory in required:
        (source / directory).mkdir(parents=True)
    report = source / "map-ingestion-west/reports/reviewed-capture-coverage.json"
    report.write_text("old report")
    prior = backup / "current" / report.relative_to(source)
    prior.parent.mkdir(parents=True)
    prior.write_text("prior backup")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone = fake_bin / "rclone"
    rclone.write_text(
        f"#!{sys.executable}\n"
        "import hashlib, os, pathlib, shutil, sys\n"
        "args=sys.argv[1:]; command=args[0]\n"
        "source=pathlib.Path(os.environ['TEST_SOURCE'])\n"
        "report=pathlib.Path('map-ingestion-west/reports/reviewed-capture-coverage.json')\n"
        "if command == 'lsf': print(report)\n"
        "elif command == 'copy':\n"
        "    destination=pathlib.Path(args[2])/report\n"
        "    if destination.exists():\n"
        "        archive=pathlib.Path(args[args.index('--backup-dir')+1])/report\n"
        "        archive.parent.mkdir(parents=True, exist_ok=True)\n"
        "        shutil.copy2(destination, archive)\n"
        "    destination.parent.mkdir(parents=True, exist_ok=True)\n"
        "    shutil.copy2(source/report, destination)\n"
        "    (source/report).write_text('new report')\n"
        "elif '--output-file' in args:\n"
        "    digest=hashlib.md5((source/report).read_bytes()).hexdigest()\n"
        "    output=pathlib.Path(args[args.index('--output-file')+1])\n"
        "    output.write_text(f'{digest}  {report}\\n')\n"
        "    if os.environ['CHANGE_AGAIN'] == '1':\n"
        "        (source/report).write_text('changed again')\n"
        "else:\n"
        "    receipt=pathlib.Path(args[args.index('-C')+1]).read_text().split()[0]\n"
        "    actual=hashlib.md5((pathlib.Path(args[1])/report).read_bytes()).hexdigest()\n"
        "    sys.exit(0 if receipt == actual else 1)\n"
    )
    rclone.chmod(0o755)
    for name, text in {
        "flock": "#!/bin/sh\nexit 0\n",
        "df": (
            "#!/bin/sh\nprintf 'Filesystem blocks used available capacity mount\\n"
            "fixture 100000000000 60000000000 40000000000 60%% /fixture\\n'\n"
        ),
    }.items():
        path = fake_bin / name
        path.write_text(text)
        path.chmod(0o755)
    document = next(
        d
        for d in yaml.safe_load_all(
            (ROOT / "storage/k8s/dagster-artifacts-east.yaml").read_text()
        )
        if d["kind"] == "CronJob"
    )
    script = document["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0][
        "args"
    ][0]
    # Shrink the fixture's inventory floor. Keep the actual copy/check/publish commands intact.
    # Rewrite script-owned scratch paths before inserting fixture paths containing /tmp/.
    script = script.replace("/tmp/", f"{scratch}/").replace(
        '"${source_files}" -ge 50000', '"${source_files}" -ge 1'
    )
    script = script.replace("source_root=/source", f"source_root='{source}'")
    script = script.replace("backup_root=/backup", f"backup_root='{backup}'")
    env = os.environ | {
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "HOSTNAME": "fixture",
        "TEST_SOURCE": str(source),
        "CHANGE_AGAIN": "1" if change_after_receipt else "0",
    }
    result = subprocess.run(["bash", "-euc", script], env=env, capture_output=True, text=True)
    assert result.returncode == (1 if change_after_receipt else 0), result.stderr
    assert (backup / "latest-success").exists() is (not change_after_receipt)
    if not change_after_receipt:
        assert (backup / "current" / report.relative_to(source)).read_text() == "new report"
        archived = list((backup / "versions").rglob("reviewed-capture-coverage.json"))
        assert len(archived) == 2
        assert {p.read_text() for p in archived} == {"prior backup", "old report"}
