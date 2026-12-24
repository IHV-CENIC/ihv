"""Shared generic helpers for shell-script regression tests."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any


_KUBECTL_SECRET_FAKE = r"""
import json
import re
import sys
from pathlib import Path

config = json.loads(Path(sys.argv[0] + ".json").read_text(encoding="utf-8"))
args = sys.argv[1:]
if config["log"]:
    with open(config["log"], "a", encoding="utf-8") as log:
        log.write(" ".join(args) + "\n")
shape_ok = (
    len(args) == 7 and args[0] == "-n" and args[2:4] == ["get", "secret"] and args[5] == "-o"
)
template = re.fullmatch(
    r'go-template=\{\{with \.data\}\}\{\{with index \. "([^"]+)"\}\}'
    r"\{\{base64decode \.\}\}\{\{end\}\}\{\{end\}\}",
    args[-1] if args else "",
)
if not shape_ok or template is None:
    print("unexpected kubectl call: " + " ".join(args), file=sys.stderr)
    raise SystemExit(2)
secret = config["secrets"].get(args[1] + "/" + args[4])
if secret is None:
    print('Error from server (NotFound): secrets "' + args[4] + '" not found', file=sys.stderr)
    raise SystemExit(1)
sys.stdout.write(secret.get(template.group(1), ""))
"""


def write_executable(path: Path, content: str) -> None:
    """Write one executable test double to disk.

    Args:
        path: Destination path for the generated executable.
        content: Script or program source written as UTF-8 text.
    """
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


_RECORDING_KUBECTL = r"""
import json
import shutil
import sys
from pathlib import Path

args = sys.argv[1:]
folder = Path(__file__).resolve().parent.parent
piped = any(a == "-f" and b == "-" for a, b in zip(args, args[1:]))
for arg in args:
    if arg.startswith("--from-file="):
        source = Path(arg.split("=", 1)[1])
        shutil.copy(source, folder / source.name)
with open(folder / "calls.jsonl", "a", encoding="utf-8") as log:
    log.write(json.dumps({"args": args, "stdin": sys.stdin.read() if piped else None}) + "\n")
"""


def write_recording_kubectl(folder: Path) -> Path:
    """Write a fake ``kubectl`` and a ``python3`` of this interpreter into ``folder/bin``.

    The fake answers each call with status 0 and no output. It appends the arguments, and the
    standard input of a ``-f -`` call, as one JSON line to ``folder/calls.jsonl``. It copies
    each ``--from-file`` source into ``folder``.

    Args:
        folder: New folder for the fake and its records.

    Returns:
        The ``bin`` folder to put first on ``PATH``.
    """
    commands = folder / "bin"
    commands.mkdir(parents=True)
    write_executable(commands / "kubectl", f"#!{sys.executable}\n{_RECORDING_KUBECTL}")
    # A link would lose the virtual environment, which Python finds next to the path it runs.
    write_executable(commands / "python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    return commands


def recorded_kubectl_calls(folder: Path) -> list[dict[str, Any]]:
    """Return the calls that ``write_recording_kubectl`` recorded, in order.

    Args:
        folder: The folder given to ``write_recording_kubectl``.

    Returns:
        One mapping of ``args`` and ``stdin`` for each call.
    """
    log = folder / "calls.jsonl"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def copy_executable(src: Path, dest: Path) -> None:
    """Copy one checked-in script into a temp location with execute permissions.

    Args:
        src: Existing script to copy.
        dest: Destination path for the executable copy.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)


def read_lines(path: Path) -> list[str]:
    """Return a UTF-8 text file split into lines.

    Args:
        path: Text file to read.

    Returns:
        File contents split on line boundaries without trailing newline characters.
    """
    return path.read_text(encoding="utf-8").splitlines()


def write_arg_logger_executable(path: Path, log_env_var: str) -> None:
    """Write a shell command double that appends its argv string to a log file.

    Args:
        path: Destination executable path.
        log_env_var: Environment variable whose value points at the log file.
    """
    write_executable(
        path,
        f'#!/bin/bash\nset -euo pipefail\nprintf \'%s\\n\' "$*" >>"${{{log_env_var}}}"\n',
    )


def run_shell(
    script: str,
    env: dict[str, str] | None = None,
    *,
    sources: Iterable[str | Path] = (),
    cwd: str | Path | None = None,
    timeout: float | None = None,
    bash: str | Path = "/bin/bash",
) -> subprocess.CompletedProcess[str]:
    """Run one short shell snippet in a clean bash subprocess.

    Bash starts with ``--noprofile --norc``, so no profile or rc file changes the result.

    Args:
        script: Bash source passed to ``bash -lc``.
        env: Optional subprocess environment. Defaults to the current process environment.
        sources: Bash libraries to load before ``script``. When any is given, the snippet first
            runs ``set -euo pipefail`` and then sources each library in order, so a library
            that fails to load stops the run.
        cwd: Optional working directory. Defaults to the current directory.
        timeout: Optional limit in seconds for the run.
        bash: Bash executable, for a test that needs one particular build.

    Returns:
        Completed subprocess result with captured text stdout and stderr.

    Raises:
        subprocess.TimeoutExpired: If the run takes longer than ``timeout``.
    """
    source_lines = [f"source {shlex.quote(str(library))}" for library in sources]
    if source_lines:
        script = "\n".join(["set -euo pipefail", *source_lines, script])
    return subprocess.run(
        [bash, "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
        timeout=timeout,
    )


def write_kubectl_secret_fake(
    path: Path,
    secrets: Mapping[str, Mapping[str, str]],
    *,
    log: Path | None = None,
) -> None:
    """Write a kubectl double for the shared Secret value reader.

    The double accepts only the ``get secret`` call with the go-template that
    ``k8s/runtime/k8s_secret_values.sh`` sends. Like kubectl, it prints the decoded value,
    prints nothing for a missing key, and exits 1 for a missing Secret. Any other call exits 2.

    Args:
        path: Destination executable path.
        secrets: Plain data values for each Secret, keyed by ``namespace/name``.
        log: Optional file that receives one line with the arguments of each call.
    """
    config = {"secrets": secrets, "log": None if log is None else str(log)}
    Path(f"{path}.json").write_text(json.dumps(config), encoding="utf-8")
    write_executable(path, f"#!{sys.executable}{_KUBECTL_SECRET_FAKE}")
