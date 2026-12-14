"""Static checks of the guarded trainer runtime image, which has no build step to run them.

Dockerfile.runtime only copies repository code onto the pinned runtime base, so it has no RUN
step. These tests replace the import, compile, and syntax checks that a RUN step used to make.
"""

from __future__ import annotations

import ast
import re
import shlex
import subprocess
from pathlib import Path, PurePosixPath

import yaml

from dev.tools.python_source_facts import imported_names

ROOT = Path(__file__).resolve().parents[3]
TRAINER = ROOT / "splat/images/splat-trainer"
RUNTIME_ROOT = PurePosixPath("/opt/splat/runtime")
# The runtime base has the cp310 gsplat wheel, so its Python is 3.10.
IMAGE_PYTHON = (3, 10)


def _instructions(dockerfile: Path) -> list[tuple[str, list[str]]]:
    """Return each Dockerfile instruction and its arguments, with continuations joined."""
    joined = dockerfile.read_text(encoding="utf-8").replace("\\\n", " ")
    lines = [line.strip() for line in joined.splitlines()]
    return [
        (line.split()[0].upper(), shlex.split(line)[1:])
        for line in lines
        if line and not line.startswith("#")
    ]


def _image_files(dockerfile: Path) -> dict[PurePosixPath, Path]:
    """Map each image path that a COPY instruction writes to its tracked repository file."""
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.split()
    files: dict[PurePosixPath, Path] = {}
    for keyword, args in _instructions(dockerfile):
        if keyword != "COPY":
            continue
        source, destination = args
        if source.endswith("/"):
            for path in tracked:
                if path.startswith(source) and "/__pycache__/" not in path:
                    files[PurePosixPath(destination) / path[len(source) :]] = ROOT / path
        else:
            files[PurePosixPath(destination)] = ROOT / source
    return files


def _runtime_modules(files: dict[PurePosixPath, Path]) -> dict[PurePosixPath, Path]:
    """Return the Python files that the image places under its runtime path."""
    return {
        path: source
        for path, source in files.items()
        if path.suffix == ".py" and RUNTIME_ROOT in path.parents
    }


def test_runtime_image_only_copies_repository_code():
    """Packages and patches belong in the runtime base, so the runtime has no RUN step.

    A COPY flag such as ``--from`` would hide its source from these checks.
    """
    instructions = _instructions(TRAINER / "Dockerfile.runtime")
    assert {keyword for keyword, _ in instructions} <= {"ARG", "FROM", "COPY", "ENTRYPOINT"}
    assert all(
        not arg.startswith("--")
        for keyword, args in instructions
        if keyword == "COPY"
        for arg in args
    )
    for path, source in _image_files(TRAINER / "Dockerfile.runtime").items():
        assert source.is_file(), (path, source)


def test_runtime_code_parses_as_the_image_python():
    """Replace the image's compile step: a newer syntax fails under the base's Python 3.10."""
    modules = _runtime_modules(_image_files(TRAINER / "Dockerfile.runtime"))
    assert RUNTIME_ROOT / "guarded_training.py" in modules
    for path, source in modules.items():
        ast.parse(source.read_text(encoding="utf-8"), str(path), feature_version=IMAGE_PYTHON)


def test_runtime_imports_resolve_to_files_in_the_image():
    """Each repository module that the runtime code imports must reach the image.

    Third-party and standard-library imports come from the runtime base. A name that starts
    with a runtime module or a top-level repository package is ours, so the image must hold
    it as a module file, as a package folder, or as an attribute of a module file.
    """
    files = _image_files(TRAINER / "Dockerfile.runtime")
    modules = _runtime_modules(files)
    local = {path.stem for path in modules if path.parent == RUNTIME_ROOT}
    packages = {
        path.split("/")[0]
        for path in subprocess.run(
            ["git", "ls-files", "*.py"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.split()
        if "/" in path
    }

    def resolves(name: str) -> bool:
        parts = name.split(".")
        for end in range(1, len(parts) + 1):
            relative = PurePosixPath(*parts[:end])
            if RUNTIME_ROOT / relative.with_suffix(".py") in files:
                return True
            if not any(RUNTIME_ROOT / relative in path.parents for path in files):
                return False
        return True

    missing = set()
    for path, source in modules.items():
        tree = ast.parse(source.read_text(encoding="utf-8"))
        package = path.relative_to(RUNTIME_ROOT).parent.parts
        for name in imported_names(ast.walk(tree), package):
            if name.split(".")[0] in local | packages and not resolves(name):
                missing.add((str(path), name))
    assert missing == set()


def test_runtime_shell_scripts_pass_the_bash_syntax_check():
    """Replace the image's ``bash -n`` step for each shell script that the image copies."""
    scripts = {
        path: source
        for path, source in _image_files(TRAINER / "Dockerfile.runtime").items()
        if path.suffix == ".sh"
    }
    assert RUNTIME_ROOT / "training-worker.sh" in scripts
    for path, source in scripts.items():
        result = subprocess.run(["bash", "-n", str(source)], capture_output=True, text=True)
        assert result.returncode == 0, (str(path), result.stderr)


def test_build_config_pins_the_runtime_base_by_digest():
    """The runtime build takes its only parent from this pin, so a tag must not move it."""
    env = yaml.safe_load((ROOT / "splat/configs/image_build.yaml").read_text(encoding="utf-8"))
    assert re.fullmatch(
        r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/splat-trainer@sha256:[0-9a-f]{64}",
        env["env"]["TRAIN_RUNTIME_BASE_IMAGE"],
    )
