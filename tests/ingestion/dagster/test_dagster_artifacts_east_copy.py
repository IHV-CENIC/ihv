"""Execute the East copy script against a source that changes during transfer."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from textwrap import dedent
from time import time

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("survey_journal", "change_after_receipt", "fresh_journal"),
    [(False, False, False), (False, True, False), (True, True, False), (True, True, True)],
)
def test_east_copy_reconciles_report_race_without_publishing_bad_receipt(
    tmp_path: Path, survey_journal: bool, change_after_receipt: bool, fresh_journal: bool
) -> None:
    """Use one survey journal snapshot and continue to reject other checksum mismatches."""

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
    report_name = (
        "map-ingestion-west/reports/survey-areas/state.json"
        if survey_journal
        else "map-ingestion-west/reports/reviewed-capture-coverage.json"
    )
    report = source / report_name
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("old report")
    old_time = time() - 7200
    if not fresh_journal:
        os.utime(report, (old_time, old_time))
    stable = source / "map-ingestion/cache/stable.txt"
    stable.write_text("stable file")
    os.utime(stable, (old_time, old_time))
    (source / "map-ingestion/cache/fresh.txt").write_text("still changing")
    prior = backup / "current" / report_name
    prior.parent.mkdir(parents=True)
    prior.write_text("prior backup")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone = fake_bin / "rclone"
    rclone.write_text(
        f"#!{sys.executable}\n"
        + dedent(
            r"""
            import hashlib
            import os
            from pathlib import Path
            import shutil
            import sys
            import time

            command, directory, *args = sys.argv[1:]
            source = Path(os.environ["TEST_SOURCE"])
            report = os.environ["TEST_REPORT"]
            root = Path(directory)

            def argument_path(flag):
                return Path(args[args.index(flag) + 1])

            if "--files-from" in args:
                files = argument_path("--files-from").read_text().splitlines()
            else:
                files = [
                    str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()
                ]

            def digest(relative):
                return hashlib.md5((root / relative).read_bytes()).hexdigest()

            if command == "lsf":
                assert args[args.index("--min-age") + 1] == "1h"
                cutoff = time.time() - 3600
                files = [path for path in files if (root / path).stat().st_mtime < cutoff]
                print(*files, sep="\n")
            elif command == "copy":
                for relative in files:
                    original = root / relative
                    destination = Path(args[0]) / relative
                    if (
                        destination.exists()
                        and destination.read_bytes() != original.read_bytes()
                    ):
                        archive = argument_path("--backup-dir") / relative
                        archive.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(destination, archive)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(original, destination)
                if report in files:
                    replacement = "new report" if root == source else "changed again"
                    (source / report).write_text(replacement)
            elif "-C" not in args:
                hashes = "".join(f"{digest(path)}  {path}\n" for path in files)
                if "--output-file" in args:
                    argument_path("--output-file").write_text(hashes)
                else:
                    sys.stdout.write(hashes)
                if root == source and report in files and os.environ["CHANGE_AGAIN"] == "1":
                    (source / report).write_text("changed again")
            else:
                rows = argument_path("-C").read_text().splitlines()
                expected = {row[34:]: row[:32] for row in rows}
                actual = {path: digest(path) for path in files}
                sys.exit(0 if expected == actual else 1)
            """
        )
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
        "TEST_REPORT": report_name,
        "CHANGE_AGAIN": "1" if change_after_receipt else "0",
    }
    result = subprocess.run(["bash", "-euc", script], env=env, capture_output=True, text=True)
    succeeds = survey_journal or not change_after_receipt
    assert result.returncode == (0 if succeeds else 1), result.stderr
    assert (backup / "latest-success").exists() is succeeds
    if succeeds:
        assert not (backup / "current/map-ingestion/cache/fresh.txt").exists()
        run = (backup / "latest-success").read_text().strip()
        receipt = (backup / f"receipts/{run}.md5").read_text().splitlines()
        assert {row[34:] for row in receipt} == {report_name, "map-ingestion/cache/stable.txt"}
        assert len(receipt) == 2
        expected_report = "old report" if survey_journal else "new report"
        assert (backup / "current" / report_name).read_text() == expected_report
        archived = list((backup / "versions").rglob(report.name))
        assert len(archived) == (1 if survey_journal else 2)
        assert {p.read_text() for p in archived} == (
            {"prior backup"} if survey_journal else {"prior backup", "old report"}
        )
    if survey_journal:
        assert report.read_text() == "changed again"
        assert not list((backup / "receipts/.incoming").iterdir())
