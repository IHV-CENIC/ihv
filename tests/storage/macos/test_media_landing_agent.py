"""Contracts for the backup-Mac media-landing LaunchAgent, wrapper, and installer."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess

from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).parents[3]
RUNNER = REPO_ROOT / "storage/macos/run-media-landing.sh"
PLIST = REPO_ROOT / "storage/macos/com.ihv.media-landing.plist.tpl"
SUPPORT = REPO_ROOT / "storage/macos/install_macos_support.sh"
UPLOAD_SCRIPT = REPO_ROOT / "storage/scripts/nightly_upload/upload_ihv_data.sh"


def _rclone_s3_defaults(text: str) -> dict[str, str]:
    return dict(re.findall(r'^\s*export (RCLONE_S3_[A-Z_]+)="([^"]*)"', text, re.M))


def _payload(tmp_path: Path) -> Path:
    """Stage the wrapper beside links to the repository packages, as the installer would."""

    payload = tmp_path / "Scripts"
    payload.mkdir()
    shutil.copy2(RUNNER, payload / RUNNER.name)
    for package in ("storage", "common"):
        (payload / package).symlink_to(REPO_ROOT / package)
    return payload


def _recording_python(tmp_path: Path) -> tuple[Path, Path]:
    record = tmp_path / "python-call.json"
    script = (
        "import json, os, sys\n"
        "if sys.argv[1] == '-c':\n"
        "    raise SystemExit(0)\n"
        "keep = ('RCLONE_S3_', 'PYTHONPATH')\n"
        "env = {k: v for k, v in os.environ.items() if k.startswith(keep)}\n"
        f"json.dump({{'argv': sys.argv[1:], 'env': env}}, open({str(record)!r}, 'w'))\n"
    )
    fake = tmp_path / "bin/python3"
    fake.parent.mkdir()
    write_executable(fake, f"#!{shutil.which('python3')}\n{script}")
    return fake, record


def test_wrapper_uses_the_nightly_rclone_s3_settings() -> None:
    """A landed object must match the nightly's copy, so the nightly does not send it again."""

    wrapper = _rclone_s3_defaults(RUNNER.read_text(encoding="utf-8"))
    nightly = _rclone_s3_defaults(UPLOAD_SCRIPT.read_text(encoding="utf-8"))
    assert wrapper
    assert wrapper == nightly


def test_wrapper_passes_the_nightly_tree_the_nvme_tree_and_the_s3_prefix(
    tmp_path: Path,
) -> None:
    """Seed from the external tree that the nightly uploads, and land the NVMe tree too."""

    payload = _payload(tmp_path)
    fake, record = _recording_python(tmp_path)
    environment = {
        "HOME": str(tmp_path / "home"),
        "PATH": "/usr/bin:/bin",
        "IHV_PYTHON": str(fake),
        "S3_BUCKET": "ihv-cenic",
        "S3_ENDPOINT_URL": "https://s3-west.example.test",
    }

    subprocess.run(["bash", str(payload / RUNNER.name)], env=environment, check=True)

    call = json.loads(record.read_text(encoding="utf-8"))
    assert call["argv"] == [
        "-m",
        "storage.scripts.landing.media_landing",
        "--nightly-tree",
        "/Volumes/ihv-studio-ext/IHV-UPLOAD",
        "--tree",
        "/Volumes/ihv-cenic-nvme/IHV-UPLOAD",
        "--destination",
        ":s3:ihv-cenic/IHV_UPLOAD",
    ]
    assert call["env"]["RCLONE_S3_ENDPOINT"] == "https://s3-west.example.test"
    assert call["env"]["PYTHONPATH"].split(os.pathsep)[0] == str(payload)


def test_wrapper_refuses_to_run_without_its_installed_module(tmp_path: Path) -> None:
    """Fail fast when the installed payload is incomplete."""

    lone = tmp_path / "Scripts"
    lone.mkdir()
    shutil.copy2(RUNNER, lone / RUNNER.name)

    result = subprocess.run(
        ["bash", str(lone / RUNNER.name)],
        env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "S3_BUCKET": "ihv-cenic"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "media landing module not found" in result.stderr


def test_launchagent_runs_every_five_minutes() -> None:
    """Start the agent every 5 minutes through the installed wrapper."""

    definition = plistlib.loads(PLIST.read_bytes())
    assert definition["StartInterval"] == 300
    assert definition["ProgramArguments"] == ["@@SCRIPTS_DIR@@/run-media-landing.sh"]


def _install_payload(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    scripts = tmp_path / "Scripts"
    scripts.mkdir(exist_ok=True)
    return run_shell(
        'macos_install_plist() { echo "plist $1"; }\nmacos_install_media_landing_payload',
        {
            "PATH": "/usr/bin:/bin",
            "MACOS_INSTALL_REPO_ROOT": str(REPO_ROOT),
            "MACOS_INSTALL_SOURCE_DIR": str(REPO_ROOT / "storage/macos"),
            "MACOS_INSTALL_SCRIPTS_DIR": str(scripts),
        },
        sources=[SUPPORT],
    )


def test_installer_stages_the_landing_payload_beside_the_nightly_venv(tmp_path: Path) -> None:
    """Stage the wrapper, module, lock runtime, and helpers, then render the plist."""

    venv_python = tmp_path / "Scripts/upload-venv/bin/python3"
    venv_python.parent.mkdir(parents=True)
    write_executable(venv_python, "#!/bin/sh\n")

    result = _install_payload(tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "plist com.ihv.media-landing.plist.tpl"
    scripts = tmp_path / "Scripts"
    for staged in (
        "run-media-landing.sh",
        "storage/scripts/landing/media_landing.py",
        "storage/scripts/locks/local_operation_lock.py",
        "common/io/json_helpers.py",
        "common/values/time_helpers.py",
    ):
        assert (scripts / staged).is_file(), staged
    assert os.access(scripts / "run-media-landing.sh", os.X_OK)


def test_installer_needs_the_nightly_venv_first(tmp_path: Path) -> None:
    """Stop before staging anything when the nightly venv is missing."""

    result = _install_payload(tmp_path)

    assert result.returncode == 1
    assert "Install the nightly payload first" in result.stderr
    assert not (tmp_path / "Scripts/run-media-landing.sh").exists()
