"""Read and write PurpleAir environment files without evaluation or secret leakage."""

from __future__ import annotations

import os
from pathlib import Path
import re


_ASSIGNMENT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def load_environment_file(path: Path) -> dict[str, str]:
    """Return literal assignments from one dotenv/Kubernetes env file."""

    if not path.is_file():
        raise ValueError(f"Environment file does not exist: {path}")
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").lstrip()
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not _ASSIGNMENT_NAME.fullmatch(name):
            raise ValueError(f"Invalid environment assignment on line {line_number} of {path}")
        if name in values:
            raise ValueError(f"Duplicate environment assignment {name} in {path}")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[name] = value
    return values


def load_environment_value(path: Path, name: str) -> str:
    """Return one non-empty process or file assignment without evaluating it."""

    process_value = os.environ.get(name, "")
    if process_value:
        return process_value
    value = load_environment_file(path).get(name, "")
    if not value:
        raise ValueError(f"{name} is required in the environment or {path}")
    return value


def write_private_environment_file(path: Path, values: dict[str, str]) -> None:
    """Write a private Kubernetes ``--from-env-file`` input.

    Args:
        path: Private environment-file destination.
        values: Literal one-line environment values.

    Raises:
        OSError: If the file cannot be created, secured, or written.
        ValueError: If a value contains a line break or NUL byte.
    """

    unsafe = [key for key, value in values.items() if any(char in value for char in "\r\n\0")]
    if unsafe:
        raise ValueError(
            f"Environment values contain a line break or NUL: {', '.join(unsafe)}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"
    path.write_text(body, encoding="utf-8")
    path.chmod(0o600)


__all__ = [
    "load_environment_file",
    "load_environment_value",
    "write_private_environment_file",
]
