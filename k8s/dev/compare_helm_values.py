#!/usr/bin/env python3
"""Compare a Helm release's user-supplied values with a repository YAML file."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

try:
    import yaml
except ModuleNotFoundError:
    repo_python = Path(__file__).parents[1] / ".venv" / "bin" / "python"
    already_in_repo_venv = Path(sys.prefix).resolve() == repo_python.parents[1].resolve()
    if already_in_repo_venv or not repo_python.is_file():
        raise
    os.execv(repo_python, [str(repo_python), *sys.argv])


def difference_paths(live: Any, desired: Any, path: str = "") -> list[str]:
    """Return value paths that differ without exposing their contents."""

    if isinstance(live, dict) and isinstance(desired, dict):
        paths: list[str] = []
        for key in sorted(live.keys() | desired.keys()):
            child = f"{path}.{key}" if path else str(key)
            if key not in live:
                paths.append(f"missing-live:{child}")
            elif key not in desired:
                paths.append(f"extra-live:{child}")
            else:
                paths.extend(difference_paths(live[key], desired[key], child))
        return paths
    if isinstance(live, list) and isinstance(desired, list):
        if len(live) != len(desired):
            return [f"changed:{path}"]
        paths = []
        for index, (live_item, desired_item) in enumerate(zip(live, desired, strict=True)):
            paths.extend(difference_paths(live_item, desired_item, f"{path}[{index}]"))
        return paths
    return [] if live == desired else [f"changed:{path}"]


def main() -> int:
    """Load both value sets, report only differing paths, and fail on drift."""

    parser = argparse.ArgumentParser()
    parser.add_argument("release")
    parser.add_argument("values", type=Path)
    parser.add_argument("--namespace", required=True)
    args = parser.parse_args()

    completed = subprocess.run(
        [
            "helm",
            "get",
            "values",
            args.release,
            "--namespace",
            args.namespace,
            "--output",
            "json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    live = json.loads(completed.stdout)
    desired = yaml.safe_load(args.values.read_text(encoding="utf-8"))
    differences = difference_paths(live, desired)
    if differences:
        print("Helm values differ at these redacted paths:")
        print("\n".join(differences))
        return 1
    print("Helm user-supplied values exactly match the repository values.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
