"""Contracts for the backup-Mac Nextcloud push LaunchAgent, wrapper, and installer."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).parents[3]
RUNNER = REPO_ROOT / "storage/macos/run-nextcloud-push.sh"
PLIST = REPO_ROOT / "storage/macos/com.ihv.nextcloud-push.plist.tpl"
SUPPORT = REPO_ROOT / "storage/macos/install_macos_support.sh"
SECRET = "app-password-for-tests"


def _payload(tmp_path: Path) -> Path:
    """Stage the wrapper beside links to the repository packages, as the installer would."""

    payload = tmp_path / "Scripts"
    payload.mkdir()
    shutil.copy2(RUNNER, payload / RUNNER.name)
    for package in ("storage", "common"):
        (payload / package).symlink_to(REPO_ROOT / package)
    return payload


def _fakes(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Return a recording Python, an rclone that obscures stdin, and the record path."""

    record = tmp_path / "python-call.json"
    python = tmp_path / "bin/python3"
    python.parent.mkdir()
    write_executable(
        python,
        f"#!{shutil.which('python3')}\n"
        "import json, os, sys\n"
        "if sys.argv[1] == '-c':\n"
        "    raise SystemExit(0)\n"
        "env = {k: v for k, v in os.environ.items() if 'NEXTCLOUD' in k}\n"
        f"json.dump({{'argv': sys.argv[1:], 'env': env}}, open({str(record)!r}, 'w'))\n",
    )
    rclone = tmp_path / "bin/rclone"
    obscure = '[ "$1 $2" = "obscure -" ] || exit 9\nprintf "obscured(%s)" "$(cat)"\n'
    write_executable(rclone, f"#!/bin/sh\n{obscure}")
    return python, rclone, record


def _environment(tmp_path: Path, python: Path, rclone: Path) -> dict[str, str]:
    home = tmp_path / "home"
    env_file = home / ".config/ihv/nextcloud-push.env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text(
        "NEXTCLOUD_URL=https://cloud.example.test/remote.php/dav/files/ihv\n"
        "NEXTCLOUD_USER=ihv\n"
        f"NEXTCLOUD_APP_PASSWORD={SECRET}\n",
        encoding="utf-8",
    )
    return {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "IHV_PYTHON": str(python),
        "RCLONE": str(rclone),
    }


def test_wrapper_passes_both_shares_and_keeps_the_password_out_of_arguments(
    tmp_path: Path,
) -> None:
    """Push the two IHV-UPLOAD trees and IHV, and give rclone only the obscured password."""

    payload = _payload(tmp_path)
    python, rclone, record = _fakes(tmp_path)

    subprocess.run(
        ["bash", str(payload / RUNNER.name), "--dry-run", "--sync-now"],
        env=_environment(tmp_path, python, rclone),
        check=True,
    )

    call = json.loads(record.read_text(encoding="utf-8"))
    assert call["argv"] == [
        "-m",
        "storage.scripts.landing.nextcloud_push",
        "--remote",
        "nextcloud:",
        "--rclone",
        str(rclone),
        "--max-moves",
        "2000",
        "--share",
        "IHV-UPLOAD",
        "/Volumes/ihv-cenic-nvme/IHV-UPLOAD",
        "/Volumes/ihv-studio-ext/IHV-UPLOAD",
        "--share",
        "IHV",
        "/Volumes/ihv-studio-ext/IHV",
        "--dry-run",
        "--sync-now",
    ]
    assert call["env"]["RCLONE_CONFIG_NEXTCLOUD_PASS"] == f"obscured({SECRET})"
    assert call["env"]["RCLONE_CONFIG_NEXTCLOUD_VENDOR"] == "nextcloud"
    assert "NEXTCLOUD_APP_PASSWORD" not in call["env"]
    assert SECRET not in " ".join(call["argv"])


def test_wrapper_stops_without_the_nextcloud_settings(tmp_path: Path) -> None:
    """Fail before rclone or Python runs when the environment file is missing."""

    payload = _payload(tmp_path)
    python, rclone, record = _fakes(tmp_path)

    result = subprocess.run(
        ["bash", str(payload / RUNNER.name)],
        env={
            "HOME": str(tmp_path),
            "PATH": "/usr/bin:/bin",
            "IHV_PYTHON": str(python),
            "RCLONE": str(rclone),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "NEXTCLOUD_URL is required" in result.stderr
    assert not record.exists()


def test_launchagent_runs_every_ten_minutes() -> None:
    """Start the agent every 10 minutes through the installed wrapper."""

    definition = plistlib.loads(PLIST.read_bytes())
    assert definition["StartInterval"] == 600
    assert definition["ProgramArguments"] == ["@@SCRIPTS_DIR@@/run-nextcloud-push.sh"]


def _install_payload(
    tmp_path: Path, *, venv: bool, env_file: bool
) -> subprocess.CompletedProcess[str]:
    scripts = tmp_path / "Scripts"
    home = tmp_path / "home"
    if venv:
        python = scripts / "upload-venv/bin/python3"
        python.parent.mkdir(parents=True)
        write_executable(python, "#!/bin/sh\n")
    if env_file:
        settings = home / ".config/ihv/nextcloud-push.env"
        settings.parent.mkdir(parents=True)
        settings.write_text("NEXTCLOUD_URL=https://cloud.example.test\n", encoding="utf-8")
    scripts.mkdir(exist_ok=True)
    return run_shell(
        'macos_install_plist() { echo "plist $1"; }\nmacos_install_nextcloud_push_payload',
        {
            "HOME": str(home),
            "PATH": "/usr/bin:/bin",
            "MACOS_INSTALL_REPO_ROOT": str(REPO_ROOT),
            "MACOS_INSTALL_SOURCE_DIR": str(REPO_ROOT / "storage/macos"),
            "MACOS_INSTALL_SCRIPTS_DIR": str(scripts),
        },
        sources=[SUPPORT],
    )


def test_installer_stages_the_push_payload_beside_the_nightly_venv(tmp_path: Path) -> None:
    """Stage the wrapper, the module, and its helpers, then render the plist."""

    result = _install_payload(tmp_path, venv=True, env_file=True)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "plist com.ihv.nextcloud-push.plist.tpl"
    scripts = tmp_path / "Scripts"
    for staged in (
        "run-nextcloud-push.sh",
        "storage/scripts/__init__.py",
        "storage/scripts/landing/nextcloud_push.py",
        "storage/scripts/landing/nextcloud_share_moves.py",
        "common/io/json_helpers.py",
        "common/values/time_helpers.py",
    ):
        assert (scripts / staged).is_file(), staged
    assert os.access(scripts / "run-nextcloud-push.sh", os.X_OK)
    imported = subprocess.run(
        [sys.executable, "-S", "-c", "import storage.scripts.landing.nextcloud_push"],
        env={"PYTHONPATH": str(scripts)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert imported.returncode == 0, imported.stderr


def test_installer_needs_the_venv_and_the_nextcloud_settings_first(tmp_path: Path) -> None:
    """Stop before staging anything when the venv or the Nextcloud env file is missing."""

    no_venv = _install_payload(tmp_path / "a", venv=False, env_file=True)
    no_settings = _install_payload(tmp_path / "b", venv=True, env_file=False)

    assert no_venv.returncode == 1
    assert "Install the nightly payload first" in no_venv.stderr
    assert no_settings.returncode == 1
    assert "NEXTCLOUD_APP_PASSWORD" in no_settings.stderr
    for root in (tmp_path / "a", tmp_path / "b"):
        assert not (root / "Scripts/run-nextcloud-push.sh").exists()
