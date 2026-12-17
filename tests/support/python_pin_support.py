"""Read the Python packages that an image installs from files, with the versions that pin them.

An image copies a requirements file into its context and installs it. When two images must run
one version of a package, both also copy a constraints file from ``dev/install/constraints/``
and install with ``-c``. A requirements line then names only the package, and the constraints
file names its version. ``image_packages`` joins both files and checks that link.
"""

from __future__ import annotations

from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parents[2]
CONSTRAINTS = "dev/install/constraints/"
_LINE = re.compile(r"(?P<name>[A-Za-z0-9][\w.-]*)(?:\[[^\]]+\])?(?:==(?P<version>\S+))?")
_COPY = re.compile(r"^COPY (?P<source>\S+\.txt) (?P<destination>\S+)$", re.M)


def distribution(name: str) -> str:
    """Normalize a distribution name as pip does, so two spellings compare equal."""
    return re.sub(r"[-_.]+", "-", name).lower()


def file_pins(path: str) -> dict[str, str]:
    """Return each package of a requirements or constraints file with its version.

    A package with no version maps to an empty string. Comments and blank lines are skipped.
    """
    pins: dict[str, str] = {}
    for line in (REPO_ROOT / path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        match = _LINE.fullmatch(line.split(" --hash=")[0].strip())
        assert match is not None, f"{path}: {line}"
        pins[distribution(match["name"])] = match["version"] or ""
    return pins


def image_packages(dockerfile_path: str) -> dict[str, str]:
    """Return each package that a Dockerfile installs from its copied files, with its version.

    The check fails when a requirements line has no version and no copied constraints file
    names it, when a constraints file names a package that the image does not install or that
    its requirements file also pins, or when the Dockerfile copies a constraints file and never
    installs with it.
    """
    dockerfile = (REPO_ROOT / dockerfile_path).read_text(encoding="utf-8")
    requirements: dict[str, str] = {}
    constraints: dict[str, str] = {}
    for copy in _COPY.finditer(dockerfile):
        if copy["source"].startswith(CONSTRAINTS):
            used = rf"(?:-c|--constraint) {re.escape(copy['destination'])}\b"
            assert re.search(used, dockerfile), (
                f"{dockerfile_path}: no -c {copy['destination']}"
            )
            constraints.update(file_pins(copy["source"]))
        else:
            requirements.update(file_pins(copy["source"]))
    for name, version in constraints.items():
        assert requirements.get(name) == "", f"{dockerfile_path}: {name} is not left to -c"
        requirements[name] = version
    unpinned = sorted(name for name, version in requirements.items() if not version)
    assert unpinned == [], f"{dockerfile_path}: no version for {unpinned}"
    return requirements


__all__ = ["CONSTRAINTS", "distribution", "file_pins", "image_packages"]
