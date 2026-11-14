"""Backport the public packaging import for the pinned Torch extension loader.

Torch 2.1 imports Setuptools' removed pkg_resources module for its vendored packaging.
Use the installed packaging module while retaining the qualified Torch/CUDA family.
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import re


def patch_torch_cpp_extension(target: Path) -> bool:
    """Repair the known legacy import, leaving compatible overrides unchanged."""
    source = target.read_text(encoding="utf-8")
    legacy = re.compile(r"^from pkg_resources import packaging([ \t]*(?:#[^\n]*)?)$", re.M)
    imports = [
        line
        for line in source.splitlines()
        if re.match(r"\s*(?:from pkg_resources\b|import pkg_resources\b)", line)
    ]
    if any(legacy.fullmatch(line) is None for line in imports):
        raise ValueError("unrecognized pkg_resources import in Torch extension loader")
    matches = list(legacy.finditer(source))
    if not matches:
        return False
    if len(matches) != 1:
        raise ValueError("unrecognized repeated legacy import in Torch extension loader")
    target.write_text(legacy.sub(r"import packaging.version\1", source), encoding="utf-8")
    return True


def main() -> None:
    """Patch the installed Torch loader or an explicitly selected source file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, nargs="?")
    target = parser.parse_args().target
    if target is None:
        spec = importlib.util.find_spec("torch")
        if spec is None or spec.origin is None:
            raise RuntimeError("Torch must be installed before repairing its extension loader")
        target = Path(spec.origin).parent / "utils" / "cpp_extension.py"
    changed = patch_torch_cpp_extension(target)
    print(f"Torch extension loader: {'patched' if changed else 'already compatible'}")


if __name__ == "__main__":
    main()
