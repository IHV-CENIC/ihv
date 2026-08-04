"""Load PurpleAir operator environment files without evaluating shell syntax."""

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


__all__ = ["load_environment_file", "load_environment_value"]
