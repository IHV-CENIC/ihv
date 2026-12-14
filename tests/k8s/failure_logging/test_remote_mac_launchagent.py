"""Run the shared Mac Studio LaunchAgent deploy library with a loopback ssh stand-in."""

from __future__ import annotations

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest

from tests.support.remote_mac_deploy_support import (
    ROOT,
    install_stand_ins,
    read_calls,
    synced_paths,
)

LIBRARY = "k8s/failure_logging/remote_mac_launchagent.sh"
INSTALLER = "k8s/failure_logging/install_launchagent.sh"
RUNNER = """#!/bin/sh
printf '{"tool": "runner", "argv": ["%s", "%s"], "stdin": ""}\\n' "$(umask)" "$*" \\
  >>"$FAKE_TOOL_LOG"
"""


def _bundle(tmp_path: Path, runner: str, plist: str) -> Path:
    """Stage a bundle with the install script, a recording runner, and an empty plist."""

    bundle = tmp_path / "bundle"
    script = bundle / INSTALLER
    script.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / INSTALLER, script)
    for path, text in ((runner, RUNNER), (plist, "<plist/>\n")):
        (bundle / path).parent.mkdir(parents=True, exist_ok=True)
        (bundle / path).write_text(text)
    return bundle


def _run_library(
    tmp_path: Path, body: str, stdin: str = ""
) -> subprocess.CompletedProcess[str]:
    environment = install_stand_ins(tmp_path)
    environment.update(HOME=str(tmp_path / "home"), FAKE_SSH_LOOPBACK="1")
    script = f"set -euo pipefail\ncd {shlex.quote(str(ROOT))}\nsource {LIBRARY}\n{body}"
    return subprocess.run(
        ["bash", "-c", script],
        env=environment,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


MAC_RUNNERS = (
    "k8s/monitoring/run_external_cluster_monitor.sh",
    "sensors/chirpstack/local_archive/run_watchdog.sh",
)


@pytest.mark.parametrize("runner", MAC_RUNNERS)
def test_mac_runners_use_the_project_venv(runner: str) -> None:
    """Run the Mac agents on the project venv, never on the macOS python3, which is 3.9."""

    text = (ROOT / runner).read_text(encoding="utf-8")

    assert "python=/Users/ihv/Library/Scripts/ihv/upload-venv/bin/python3\n" in text
    assert 'exec "$python" -m ' in text
    assert "/usr/bin/python3" not in text


def test_project_venv_uses_the_repository_python() -> None:
    """Create the shared Mac venv from Homebrew's Python of the suite's version."""

    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    interpreter = f"/opt/homebrew/opt/python@{version}/bin/python{version}"
    installer = (ROOT / "storage/macos/install_macos_support.sh").read_text(encoding="utf-8")

    assert f'"${{IHV_MAC_PYTHON:-{interpreter}}}" -m venv' in installer


def test_install_writes_private_env_installs_files_and_restarts_agent(tmp_path: Path) -> None:
    """Install every file with its mode, run the preflight, then reload the LaunchAgent.

    Only the environment write uses the private umask. The preflight keeps the caller's.
    """

    home = tmp_path / "home"
    bundle = _bundle(tmp_path, "jobs/run_job.sh", "jobs/com.ihv.example-job.plist")
    env_file = home / ".config/ihv/example.env"
    runner = home / "Library/Scripts/ihv/run-example-job.sh"
    body = f"""
umask 022
remote_mac_init ihv@mac-studio /keys/id_ed25519 192.0.2.4 {shlex.quote(str(bundle))}
remote_mac_install_launchagent {shlex.quote(str(env_file))} jobs/run_job.sh \\
  {shlex.quote(str(runner))} jobs/com.ihv.example-job.plist --run-first
remote_mac_run {shlex.quote(str(runner))} --validate-alert-delivery "two words"
"""

    result = _run_library(tmp_path, body, stdin="SECRET='value with spaces'\n")

    assert result.returncode == 0, result.stderr
    assert env_file.read_text() == "SECRET='value with spaces'\n"
    assert env_file.stat().st_mode & 0o777 == 0o600
    assert env_file.parent.stat().st_mode & 0o777 == 0o700
    assert not Path(f"{env_file}.new").exists()
    assert runner.read_text() == RUNNER
    assert runner.stat().st_mode & 0o777 == 0o755
    plist = home / "Library/LaunchAgents/com.ihv.example-job.plist"
    assert plist.read_text() == "<plist/>\n"
    assert plist.stat().st_mode & 0o777 == 0o644
    assert (home / "Library/Logs/ihv").is_dir()
    uid = os.getuid()
    label = f"gui/{uid}/com.ihv.example-job"
    calls = [(call.tool, call.argv) for call in read_calls(tmp_path) if call.tool != "ssh"]
    assert calls == [
        ("runner", ["0022", ""]),
        ("launchctl", ["bootout", label]),
        ("launchctl", ["bootstrap", f"gui/{uid}", str(plist)]),
        ("launchctl", ["enable", label]),
        ("launchctl", ["kickstart", "-k", label]),
        ("sleep", ["2"]),
        ("launchctl", ["print", label]),
        ("runner", ["0022", "--validate-alert-delivery two words"]),
    ]
    ssh_calls = [call for call in read_calls(tmp_path) if call.tool == "ssh"]
    assert [call.argv[:-1] for call in ssh_calls] == [
        [
            "-i",
            "/keys/id_ed25519",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "BindAddress=192.0.2.4",
            "ihv@mac-studio",
        ]
    ] * 2
    assert ssh_calls[0].stdin == "SECRET='value with spaces'\n"


def test_install_without_preflight_skips_the_runner(tmp_path: Path) -> None:
    """Load the LaunchAgent directly when the caller does not ask for a first run."""

    bundle = _bundle(tmp_path, "run.sh", "com.ihv.quiet.plist")
    home = tmp_path / "home"
    body = f"""
remote_mac_init ihv@mac-studio /keys/id '' {shlex.quote(str(bundle))}
remote_mac_install_launchagent {shlex.quote(str(home / "job.env"))} run.sh \\
  {shlex.quote(str(home / "bin/run.sh"))} com.ihv.quiet.plist
"""

    result = _run_library(tmp_path, body, stdin="A=1\n")

    assert result.returncode == 0, result.stderr
    tools = [call.tool for call in read_calls(tmp_path)]
    assert "runner" not in tools
    assert tools.count("launchctl") == 5
    assert "BindAddress" not in " ".join(read_calls(tmp_path)[0].argv)


@pytest.mark.parametrize(
    ("stdin", "extra", "message"),
    [
        ("", "", "The environment text is empty."),
        ("A=1\n", "--run_first", "Usage: install_launchagent.sh"),
    ],
)
def test_install_refuses_empty_env_or_unknown_option(
    tmp_path: Path, stdin: str, extra: str, message: str
) -> None:
    """Exit 2 before any install step and keep the current environment file."""

    bundle = _bundle(tmp_path, "run.sh", "com.ihv.quiet.plist")
    env_file = tmp_path / "home/.config/ihv/job.env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text("KEEP=1\n")
    body = f"""
remote_mac_init ihv@mac-studio /keys/id '' {shlex.quote(str(bundle))}
remote_mac_install_launchagent {shlex.quote(str(env_file))} run.sh \\
  {shlex.quote(str(tmp_path / "home/bin/run.sh"))} com.ihv.quiet.plist {extra}
"""

    result = _run_library(tmp_path, body, stdin=stdin)

    assert result.returncode == 2
    assert message in result.stderr
    assert env_file.read_text() == "KEEP=1\n"
    assert not Path(f"{env_file}.new").exists()
    assert not (tmp_path / "home/bin/run.sh").exists()
    assert [call.tool for call in read_calls(tmp_path)] == ["ssh"]


def test_sync_creates_bundle_then_copies_paths_with_alert_package(tmp_path: Path) -> None:
    """Send the named paths, the installer, and the alert package over the same ssh options.

    A quote inside an option is doubled, which is how rsync escapes it in ``-e``.
    """

    body = """
remote_mac_init ihv@mac-studio "/keys/it's key" 192.0.2.4 /remote/bundle
FAKE_SSH_LOOPBACK=0 remote_mac_sync k8s/monitoring/external_cluster_monitor.py
"""

    result = _run_library(tmp_path, body)

    assert result.returncode == 0, result.stderr
    mkdir, rsync = read_calls(tmp_path)
    assert shlex.split(mkdir.argv[-1]) == ["mkdir", "-p", "/remote/bundle"]
    assert rsync.argv[:6] == [
        "-aR",
        "--exclude",
        "__pycache__",
        "--exclude",
        "*.pyc",
        "-e",
    ]
    assert rsync.argv[6] == (
        "ssh '-i' '/keys/it''s key' '-o' 'BatchMode=yes' '-o' 'ConnectTimeout=10' "
        "'-o' 'StrictHostKeyChecking=accept-new' '-o' 'BindAddress=192.0.2.4'"
    )
    paths = synced_paths(rsync)
    assert paths[:2] == [
        "k8s/monitoring/external_cluster_monitor.py",
        "k8s/failure_logging/install_launchagent.sh",
    ]
    assert "k8s/alerting/send_failure_alert.py" in paths
    assert rsync.argv[-1] == "ihv@mac-studio:/remote/bundle/"
