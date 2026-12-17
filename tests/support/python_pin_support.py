"""Read the Python packages that an image installs from files, with the versions that pin them.

An image copies a requirements file into its context and installs it. When two images must run
one version of a package, both also copy a constraints file from ``dev/install/constraints/``
and install with ``-c``. A requirements line then names only the package, and the constraints
file names its version. ``image_packages`` joins both files and checks that link.

``pip_requirements`` reads every ``pip install`` command of a Dockerfile, manifest, or script,
so a rule can check that each package names a version. ``pip_packages`` gives the same
requirements by package name, so a test can check what an image needs without its version.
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


def requirement_name(requirement: str) -> str:
    """Return the normalized package name of a requirement such as ``name[extra]>=1``."""
    return distribution(re.split(r"[\[<>=!~;\s]", requirement, maxsplit=1)[0])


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


_PIP = re.compile(
    r"(?:^|&&|;)\s*(?:RUN\s+)?(?:[A-Z_]+=\S+\s+)*"
    r"(?:\S*python[\d.]*\S*\s+-m\s+|\S*/)?pip3?\"?\s+install\b"
    r"(?P<args>(?:[^\n\\&;|)]|\\\n)*)",
    re.M,
)
_ARG = re.compile(r"^ARG (?P<name>[A-Z0-9_]+)=(?P<value>\S+)$", re.M)
_FILE_OPTIONS = {"-r", "--requirement", "-c", "--constraint"}
_VALUE_OPTIONS = _FILE_OPTIONS | {
    "-t",
    "--target",
    "--prefix",
    "--root",
    "-i",
    "--index-url",
    "--extra-index-url",
    "-f",
    "--find-links",
    "--platform",
    "--python-version",
    "--timeout",
    "--retries",
    "--report",
    "--only-binary",
    "--no-binary",
}
_NOT_A_PACKAGE = re.compile(r"[-/.$~]|\d*>|\S*://")


def _copied_pins(source: str) -> dict[str, str]:
    """Return the pins of a copied file, whose source can start with a context folder."""
    if not (REPO_ROOT / source).is_file():
        source = source.split("/", 1)[1]
    return file_pins(source)


def _command_requirements(
    arguments: list[str], copied: dict[str, str], text: str
) -> list[str]:
    """Return the requirements of one ``pip install`` command from its arguments."""
    named: list[str] = []
    pinned: dict[str, str] = {}
    option = ""
    for value in (argument.strip("'\"") for argument in arguments):
        if option in {"-c", "--constraint"} and value in copied:
            pinned.update(_copied_pins(copied[value]))
        elif option in _FILE_OPTIONS and value in copied:
            pins = _copied_pins(copied[value])
            named += [f"{name}=={pin}" if pin else name for name, pin in pins.items()]
        elif option in _FILE_OPTIONS:
            written = rf">\s*{re.escape(value)}\b"
            assert re.search(written, text), f"{option} {value} is not a copied file"
        elif not option and not _NOT_A_PACKAGE.match(value):
            named.append(value)
        option = value if value in _VALUE_OPTIONS else ""
    found: list[str] = []
    for requirement in named:
        name = requirement_name(requirement)
        if name in pinned and not re.search(r"[<>=]", requirement):
            requirement = f"{name}=={pinned[name]}"
        found.append(requirement)
    return found


def pip_requirements(path: str) -> list[str]:
    """Return the package requirements of the ``pip install`` commands in one file.

    The commands come from Dockerfiles, manifests, shell scripts, and scripts that Python
    code runs. A requirement comes from an argument or from a requirements file that a
    Dockerfile copies and installs with ``-r``. A package that a ``-c`` file of the same
    command pins comes back with that version, and ``${NAME}`` takes its ``ARG`` default.
    Comment lines, local paths, options, shell values, and redirections are left out. The
    check fails when a ``-r`` or ``-c`` file is not copied in and no command writes it.
    """
    text = "\n".join(
        line
        for line in (REPO_ROOT / path).read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    for argument in _ARG.finditer(text):
        text = text.replace("${" + argument["name"] + "}", argument["value"])
    copied = {copy["destination"]: copy["source"] for copy in _COPY.finditer(text)}
    found: list[str] = []
    for command in _PIP.finditer(text):
        arguments = command["args"].replace("\\\n", " ").split()
        found += _command_requirements(arguments, copied, text)
    return found


def pip_packages(path: str) -> dict[str, str]:
    """Map each package of the ``pip install`` commands in one file to its requirement."""
    return {
        requirement_name(requirement): requirement for requirement in pip_requirements(path)
    }


__all__ = [
    "CONSTRAINTS",
    "distribution",
    "file_pins",
    "image_packages",
    "pip_packages",
    "pip_requirements",
    "requirement_name",
]
