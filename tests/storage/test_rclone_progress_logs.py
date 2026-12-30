"""Contracts for the progress logs of rclone commands."""

from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
_STATS = re.compile(r"--stats[ =](?!0(?:\s|$))\S")
_VISIBLE = re.compile(
    r"--stats-log-level[ =]NOTICE|--log-level[ =](?:INFO|DEBUG)"
    r"|(?:^|\s)(?:-vv?|-P|--progress)(?:\s|$)"
)


def _rclone_command_lines() -> list[tuple[str, str]]:
    """Return each tracked rclone command line, with its continuation lines joined.

    Files marked ``ihv-lint-exclude`` are frozen records, such as the October 9 copy script
    whose SHA-256 the resume Job pins, so the scan skips them.
    """

    names = subprocess.check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            ":(exclude,attr:ihv-lint-exclude)**",
            "*.yaml",
            "*.yml",
            "*.sh",
            "*.ps1",
            "*.tpl",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    lines = []
    for name in names:
        if name.startswith(("tests/", "tmp/")):
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        if "rclone" not in text:
            continue
        joined = re.sub(r"[\\`]\r?\n", " ", text)
        lines += [
            (name, " ".join(line.split()))
            for line in joined.splitlines()
            if re.search(r"\brclone\b", line)
        ]
    return lines


def test_rclone_commands_that_ask_for_stats_show_them() -> None:
    """A stopped copy must leave its progress in the log.

    rclone writes its ``--stats`` lines at INFO level by default, and its default log level is
    NOTICE. So a command that sets ``--stats`` without ``-v`` or ``--stats-log-level NOTICE``
    prints no progress. On December 8 two East copies that ran for hours left empty logs.
    """

    commands = [(name, line) for name, line in _rclone_command_lines() if _STATS.search(line)]
    hidden = [f"{name}: {line[:120]}" for name, line in commands if not _VISIBLE.search(line)]

    scanned = {name for name, _ in commands}
    assert "storage/k8s/dagster-artifacts-east.yaml" in scanned
    assert "storage/scripts/regional_reports/copy_regional_s3_reports.sh" not in scanned
    assert hidden == []
