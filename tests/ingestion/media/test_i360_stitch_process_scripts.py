"""Run the generated I360 processor script against stub tools."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ingestion.media.i360_stitch_process_scripts import build_stitch_process_script
from tests.support.shell_script_test_support import write_executable

# The MediaSDK 3.2.0 sample prints this block after each video stitch.
FEATURE_STATUS = "--- Feature Status ---\n  flowstate: ON\n---\n"
# The SDK writes warnings, such as a missing model, to standard error.
SDK_WARNING = "warning: model file not found\n"


def test_each_segment_keeps_the_mediasdk_output_in_the_metadata_folder(
    tmp_path: Path,
) -> None:
    """The SDK report of each segment stays in metadata/, after the Pod log is gone."""

    workdir = tmp_path / "work"
    source = workdir / "source"
    source.mkdir(parents=True)
    for lens in ("00", "10"):
        (source / f"VID_20260609_095116_{lens}_001.insv").write_bytes(b"raw")
    tools = tmp_path / "bin"
    tools.mkdir()
    stitcher = tools / "stub-stitcher"
    write_executable(
        stitcher,
        "#!/usr/bin/env bash\n"
        'while [ "$#" -gt 0 ]; do\n'
        '  if [ "$1" = --output ]; then printf segment > "$2"; fi\n'
        "  shift\n"
        "done\n"
        f"printf '%s' '{SDK_WARNING}' >&2\n"
        f"printf '%s' '{FEATURE_STATUS}'\n",
    )
    # The script stops at the first probe after the stitch, so no later stage needs a stub.
    write_executable(tools / "ffprobe", "#!/usr/bin/env bash\nexit 9\n")
    for tool in ("ffmpeg", "exiftool"):
        write_executable(tools / tool, "#!/usr/bin/env bash\nexit 0\n")
    env = {
        **os.environ,
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "I360_MEDIA_SDK_STITCHER": str(stitcher),
    }
    script = build_stitch_process_script(
        {"set_id": "i360-20260609-proof"}, job_id="proof", workdir=str(workdir)
    )

    result = subprocess.run(
        ["bash", "-c", script], env=env, capture_output=True, text=True, check=False
    )

    assert result.returncode == 9, result.stderr
    log = workdir / "metadata" / "segment-001.mediasdk.log"
    assert log.read_text(encoding="utf-8") == SDK_WARNING + FEATURE_STATUS
    assert FEATURE_STATUS in result.stdout


def test_a_failed_stitch_fails_the_job_and_keeps_its_log(tmp_path: Path) -> None:
    """The log pipe must not hide a nonzero MediaSDK exit."""

    workdir = tmp_path / "work"
    (workdir / "source").mkdir(parents=True)
    (workdir / "source" / "VID_20260609_095116_00_001.insv").write_bytes(b"raw")
    tools = tmp_path / "bin"
    tools.mkdir()
    stitcher = tools / "stub-stitcher"
    write_executable(
        stitcher, f"#!/usr/bin/env bash\nprintf '%s' '{SDK_WARNING}' >&2\nexit 7\n"
    )
    for tool in ("ffmpeg", "ffprobe", "exiftool"):
        write_executable(tools / tool, "#!/usr/bin/env bash\nexit 0\n")
    env = {
        **os.environ,
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "I360_MEDIA_SDK_STITCHER": str(stitcher),
    }
    script = build_stitch_process_script(
        {"set_id": "i360-20260609-proof"}, job_id="proof", workdir=str(workdir)
    )

    result = subprocess.run(
        ["bash", "-c", script], env=env, capture_output=True, text=True, check=False
    )

    assert result.returncode == 7
    log = workdir / "metadata" / "segment-001.mediasdk.log"
    assert log.read_text(encoding="utf-8") == SDK_WARNING
