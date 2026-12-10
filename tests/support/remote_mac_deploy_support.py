"""Run the Mac Studio deployers against recording stand-ins for ssh, rsync, scp, and kubectl.

Each stand-in appends one JSON record per call to a log and exits 0. The launchctl and sleep
stand-ins let the remote half run locally without launchd or a real delay. The kubectl stand-in
answers ``get secret`` with a fixture Secret. In loopback mode the ssh stand-in also runs the
remote command with the local shell, so a test can execute the remote half in a temporary
home directory.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from k8s.failure_logging.remote_alert_env import SMTP_KEYS

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "private-fixture-token"

_STAND_IN = """\
import json, os, subprocess, sys
tool = os.path.basename(sys.argv[0])
arguments = sys.argv[1:]
stdin = "" if sys.stdin.isatty() else sys.stdin.read()
with open(os.environ["FAKE_TOOL_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({"tool": tool, "argv": arguments, "stdin": stdin}) + "\\n")
if tool == "kubectl":
    namespace = arguments[arguments.index("-n") + 1]
    name = arguments[arguments.index("secret") + 1]
    path = os.path.join(os.environ["FAKE_SECRETS"], namespace, name + ".json")
    if not os.path.exists(path):
        sys.stderr.write(f'Error from server (NotFound): secrets "{name}" not found\\n')
        raise SystemExit(1)
    sys.stdout.write(open(path, encoding="utf-8").read())
elif tool == "ssh" and os.environ.get("FAKE_SSH_LOOPBACK") == "1":
    completed = subprocess.run(["/bin/sh", "-c", arguments[-1]], input=stdin, text=True)
    raise SystemExit(completed.returncode)
"""


@dataclass(frozen=True)
class ToolCall:
    """One recorded call to a stand-in tool."""

    tool: str
    argv: list[str]
    stdin: str


def install_stand_ins(tmp_path: Path) -> dict[str, str]:
    """Create the stand-in tools and return the environment that puts them first on PATH."""

    bin_directory = tmp_path / "bin"
    bin_directory.mkdir()
    for tool in ("ssh", "rsync", "scp", "kubectl", "launchctl", "sleep"):
        script = bin_directory / tool
        script.write_text(f"#!{sys.executable}\n{_STAND_IN}", encoding="utf-8")
        script.chmod(0o755)
    python = bin_directory / "python3"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    python.chmod(0o755)
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("IHV_")
    }
    environment.update(
        PATH=f"{bin_directory}{os.pathsep}{os.environ['PATH']}",
        FAKE_TOOL_LOG=str(tmp_path / "calls.jsonl"),
        FAKE_SECRETS=str(tmp_path / "secrets"),
    )
    return environment


def write_secret(tmp_path: Path, reference: str, data: dict[str, str]) -> None:
    """Store a fixture Secret that the kubectl stand-in returns for ``namespace/name``."""

    path = tmp_path / "secrets" / f"{reference}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = {key: base64.b64encode(value.encode()).decode() for key, value in data.items()}
    path.write_text(json.dumps({"data": encoded}), encoding="utf-8")


def write_alert_secrets(tmp_path: Path, smtp: str, token: str) -> None:
    """Store a complete SMTP Secret and a token Secret under the given references."""

    write_secret(tmp_path, smtp, {key: f"{key.lower()}-value" for key in SMTP_KEYS})
    write_secret(tmp_path, token, {"SENSOR_INGESTION_TOKEN": TOKEN})


def run_deployer(
    script: str,
    tmp_path: Path,
    *arguments: str,
    environment: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[ToolCall]]:
    """Run one repository deployer with the stand-ins and return its result and tool calls."""

    stand_in_environment = install_stand_ins(tmp_path)
    stand_in_environment.update(environment or {})
    result = subprocess.run(
        ["bash", str(ROOT / script), *arguments],
        env=stand_in_environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, read_calls(tmp_path)


def read_calls(tmp_path: Path) -> list[ToolCall]:
    """Return the recorded tool calls in call order."""

    log = tmp_path / "calls.jsonl"
    if not log.exists():
        return []
    return [ToolCall(**json.loads(line)) for line in log.read_text().splitlines()]


def environment_lines(text: str) -> dict[str, str]:
    """Parse ``KEY=quoted-value`` lines the way the runners' ``source`` reads them."""

    return {
        key: "".join(shlex.split(value))
        for key, value in (line.split("=", 1) for line in text.splitlines())
    }


def synced_paths(call: ToolCall) -> list[str]:
    """Return the repository paths that one rsync call sends, without options or target."""

    assert call.tool == "rsync"
    return call.argv[call.argv.index("-e") + 2 : -1]


def remote_argv(call: ToolCall) -> list[str]:
    """Split the remote command of one ssh call into the argv that the remote shell runs."""

    assert call.tool == "ssh"
    return shlex.split(call.argv[-1])
