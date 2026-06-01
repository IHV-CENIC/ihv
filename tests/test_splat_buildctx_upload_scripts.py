"""Regression tests for the splat build-context upload shell entrypoints."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import copy_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_SPLAT_BUILDCTX = REPO_ROOT / "splat" / "scripts" / "upload_splat_buildctx.sh"


def test_upload_splat_buildctx_delegates_to_archive_helper(tmp_path: Path) -> None:
    """Archive the local splat tree once, then hand off to the archive upload helper."""
    temp_repo = tmp_path / "repo"
    scripts_dir = temp_repo / "splat" / "scripts"
    scripts_dir.mkdir(parents=True)
    (temp_repo / "splat" / "marker.txt").write_text("demo\n", encoding="utf-8")

    copy_executable(
        UPLOAD_SPLAT_BUILDCTX,
        scripts_dir / "upload_splat_buildctx.sh",
    )

    delegate_log = tmp_path / "delegate.log"
    helper_stub = scripts_dir / "upload_buildctx_from_archive.sh"
    helper_stub.write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$ARCHIVE_PATH\" >\"$DELEGATE_LOG\"\n",
        encoding="utf-8",
    )
    helper_stub.chmod(0o755)

    env = os.environ.copy()
    env["DELEGATE_LOG"] = str(delegate_log)

    proc = subprocess.run(
        ["/bin/bash", str(scripts_dir / "upload_splat_buildctx.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr

    archive_path = Path(delegate_log.read_text(encoding="utf-8").strip())
    assert archive_path == temp_repo / "tmp" / "splat-buildctx.tgz"
    assert archive_path.exists()

    tar_list = subprocess.run(
        ["tar", "-tzf", str(archive_path)],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    assert "splat/marker.txt" in tar_list.stdout.splitlines()
