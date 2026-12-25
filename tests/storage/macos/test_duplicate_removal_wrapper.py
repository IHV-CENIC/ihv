"""The Mac duplicate removal wrapper runs the payload module with the upload's S3 settings."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from tests.support.shell_script_test_support import write_executable


def test_wrapper_passes_the_bucket_and_rclone_settings(tmp_path: Path) -> None:
    """The wrapper exports the bucket without a trailing slash and passes each argument."""

    root = tmp_path / "payload"
    module = root / "storage/scripts/removals/duplicate_removal.py"
    module.parent.mkdir(parents=True)
    module.write_text("")
    shutil.copyfile(
        "storage/macos/run-duplicate-removal.sh", root / "run-duplicate-removal.sh"
    )
    env_file = tmp_path / ".config/ihv/upload.env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text("S3_BUCKET=ihv-cenic/\nS3_ENDPOINT_URL=https://s3.example\n")
    calls = tmp_path / "calls"
    python = root / "python-fixture"
    write_executable(
        python,
        f"#!{sys.executable}\nimport sys,json,os\n"
        "if sys.argv[1:2] == ['-c']: raise SystemExit(0)\n"
        f"open({str(calls)!r}, 'w').write(json.dumps([sys.argv[1:], "
        "os.environ.get('RCLONE_S3_ENDPOINT'), os.environ.get('PYTHONPATH'), "
        "os.environ.get('S3_BUCKET')]))\n",
    )

    result = subprocess.run(
        ["bash", str(root / "run-duplicate-removal.sh"), "plan", "--pairs", "p.tsv"],
        env={**os.environ, "HOME": str(tmp_path), "IHV_PYTHON": str(python)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    argv, endpoint, pythonpath, bucket = json.loads(calls.read_text())
    assert argv == [
        "-m",
        "storage.scripts.removals.duplicate_removal",
        "plan",
        "--pairs",
        "p.tsv",
    ]
    assert endpoint == "https://s3.example"
    assert bucket == "ihv-cenic"
    assert pythonpath.split(":")[0] == str(root)
