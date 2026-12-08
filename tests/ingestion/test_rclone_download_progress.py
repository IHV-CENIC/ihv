"""Source downloads log their copy progress, so a stopped download leaves a trace."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess

from ingestion.kubernetes.kubernetes_rclone_container import (
    build_rclone_source_download_script,
)
from ingestion.odm.direct_odm_batch_transfer_jobs import _group_download_script
from tests.support.direct_odm_selection_test_support import selected_entry

PROGRESS_LINE = re.compile(r"NOTICE: +[\d.]+ \S*B / [\d.]+ \S*B, 100%, ")


def _run_download(script: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    assert shutil.which("rclone"), "rclone must be installed to run the download scripts"
    result = subprocess.run(
        ["sh", "-c", script.replace("/config/rclone", str(tmp_path / "config"))],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result


def test_shared_source_download_logs_its_progress(tmp_path: Path) -> None:
    """The shared download must log one progress line for its copy."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("a.JPG", "b.JPG"):
        (source / name).write_bytes(b"abc")
    script = build_rclone_source_download_script(
        source_prefix="IHV/SORTED/set",
        workdir=str(tmp_path / "work"),
        destination_name="images",
        include_patterns=("*.JPG",),
    ).replace("s3:ihv-cenic/IHV/SORTED/set/", f"{source}/")

    result = _run_download(script, tmp_path)

    assert sorted(p.name for p in (tmp_path / "work/images").iterdir()) == ["a.JPG", "b.JPG"]
    assert len(PROGRESS_LINE.findall(result.stderr)) == 1, result.stderr


def test_selected_group_download_logs_progress_for_each_member(tmp_path: Path) -> None:
    """The reviewed-selection download must log one progress line for each source member."""
    entry = selected_entry()
    script = _group_download_script(entry, str(tmp_path / "work"), max_depth=1)
    for member in entry["source_inputs"]:
        root = tmp_path / member["source"]
        root.mkdir()
        for row in entry["source_family_selection"]["source_objects"]:
            if row["source_id"] == member["source"]:
                (root / Path(row["key"]).name).write_bytes(b"abc")
        script = script.replace("s3:ihv-cenic/" + member["set_prefix"], f"{root}/")

    result = _run_download(script, tmp_path)

    assert len(PROGRESS_LINE.findall(result.stderr)) == len(entry["source_inputs"]) == 2
