"""Static checks of the guarded trainer runtime image, which has no build step to run them.

Dockerfile.runtime only copies repository code onto the pinned runtime base, so it has no RUN
step. These tests replace the import, compile, and syntax checks that a RUN step used to make.
The build stages the COPY files as one layer tar for crane, and the last tests check that tar.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

import pytest
import yaml

from dev.tools.python_source_facts import imported_names
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
TRAINER = ROOT / "splat/images/splat-trainer"
STAGER = ROOT / "splat/images/stage_runtime_layer.sh"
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


def _stage_layer(
    tmp_path: Path, context: Path, dockerfile: str, output: Path | None = None
) -> tuple[subprocess.CompletedProcess, Path, Path]:
    """Run the layer stager with a recording ``chown``, which needs root in the build Pod."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    chown_log = tmp_path / "chown.log"
    write_executable(fake_bin / "chown", f'#!/bin/sh\necho "$@" >> "{chown_log}"\n')
    output = output or tmp_path / "layer"
    proc = subprocess.run(
        ["sh", str(STAGER), str(context), dockerfile, str(output)],
        env={**os.environ, "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc, output, chown_log


def _layer_files(layer: Path) -> dict[PurePosixPath, tuple[bytes, int]]:
    """Map each regular file in a layer tar to its content and permission bits."""
    with tarfile.open(layer) as archive:
        return {
            PurePosixPath("/", member.name): (
                archive.extractfile(member).read(),
                member.mode & 0o777,
            )
            for member in archive.getmembers()
            if member.isfile()
        }


def test_runtime_layer_holds_the_files_that_kaniko_would_copy(tmp_path):
    """crane appends this tar in place of the COPY steps, so it must hold the same files.

    The clone gets a ``__pycache__`` folder, which the repository ``.dockerignore`` keeps out
    of a Kaniko build. The entrypoint file gives crane the exec-form ENTRYPOINT.
    """
    dockerfile = "splat/images/splat-trainer/Dockerfile.runtime"
    files = _image_files(ROOT / dockerfile)
    clone = tmp_path / "clone"
    for source in [*files.values(), ROOT / dockerfile]:
        target = clone / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    cache = clone / "splat/images/splat-trainer/runtime/__pycache__/guarded_training.pyc"
    cache.parent.mkdir()
    cache.write_bytes(b"cache")

    proc, output, chown_log = _stage_layer(tmp_path, clone, dockerfile)

    assert proc.returncode == 0, proc.stderr
    assert _layer_files(output / "layer.tar") == {
        path: (source.read_bytes(), source.stat().st_mode & 0o777)
        for path, source in files.items()
    }
    [entrypoint] = re.findall(
        r"^ENTRYPOINT (\[.*\])$", (ROOT / dockerfile).read_text(encoding="utf-8"), re.M
    )
    assert (output / "entrypoint").read_text() == ",".join(json.loads(entrypoint)) + "\n"
    assert chown_log.read_text() == f"-R 0:0 {output}/rootfs\n"


def _clone_with_package(tmp_path: Path, steps: str) -> Path:
    """Write a small clone with one package, one script, and a Dockerfile of ``steps``."""
    clone = tmp_path / "clone"
    (clone / "pkg/sub").mkdir(parents=True)
    for name in ["pkg/main.py", "pkg/sub/mod.py"]:
        (clone / name).write_text(f"# {name}\n")
        (clone / name).chmod(0o644)
    # A file of the clone with mode 0o755, which the layer keeps. Nothing runs it.
    (clone / "tool.sh").write_text("#!/bin/sh\n")
    (clone / "tool.sh").chmod(0o755)
    (clone / "Dockerfile").write_text(
        f"ARG BASE_TRAIN_IMAGE\nFROM ${{BASE_TRAIN_IMAGE}}\n{steps}"
    )
    return clone


def test_runtime_layer_follows_copy_semantics(tmp_path):
    """A folder source copies its contents, and a destination that ends in / is a folder."""
    clone = _clone_with_package(
        tmp_path,
        "# COPY in a comment is not a step\n\n"
        "COPY pkg/ /opt/a/\n"
        "COPY pkg /opt/b\n"
        "COPY tool.sh /opt/bin/\n"
        "COPY tool.sh /opt/c/renamed.sh\n"
        'ENTRYPOINT ["python3", "/opt/a/main.py"]\n',
    )

    proc, output, _ = _stage_layer(tmp_path, clone, "Dockerfile")

    assert proc.returncode == 0, proc.stderr
    modes = {path: mode for path, (_, mode) in _layer_files(output / "layer.tar").items()}
    assert modes == {
        PurePosixPath("/opt/a/main.py"): 0o644,
        PurePosixPath("/opt/a/sub/mod.py"): 0o644,
        PurePosixPath("/opt/b/main.py"): 0o644,
        PurePosixPath("/opt/b/sub/mod.py"): 0o644,
        PurePosixPath("/opt/bin/tool.sh"): 0o755,
        PurePosixPath("/opt/c/renamed.sh"): 0o755,
    }
    assert (output / "entrypoint").read_text() == "python3,/opt/a/main.py\n"


def test_runtime_layer_replaces_only_the_contents_of_its_output_folder(tmp_path):
    """The build Pod mounts the output folder, and a mount point cannot be removed.

    A read-only parent makes removing the folder fail in the same way. Old output goes.
    """
    clone = _clone_with_package(
        tmp_path, 'COPY pkg/ /opt/a/\nENTRYPOINT ["python3", "/opt/a/main.py"]\n'
    )
    mounts = tmp_path / "mounts"
    output = mounts / "layer"
    (output / "rootfs/opt/old").mkdir(parents=True)
    (output / "rootfs/opt/old/stale.py").write_text("stale\n")
    (output / "entrypoint").write_text("stale\n")
    mounts.chmod(0o555)
    try:
        proc, _, _ = _stage_layer(tmp_path, clone, "Dockerfile", output)
    finally:
        mounts.chmod(0o755)

    assert proc.returncode == 0, proc.stderr
    assert set(_layer_files(output / "layer.tar")) == {
        PurePosixPath("/opt/a/main.py"),
        PurePosixPath("/opt/a/sub/mod.py"),
    }
    assert (output / "entrypoint").read_text() == "python3,/opt/a/main.py\n"


def _set_extended_attribute(path: Path) -> None:
    """Give one file an extended attribute, as macOS provenance tracking can at any time."""
    setxattr = getattr(os, "setxattr", None)
    if setxattr is not None:
        setxattr(path, "user.ihv-test", b"1")
    else:
        subprocess.run(["xattr", "-w", "com.ihv.test", "1", str(path)], check=True)


def test_runtime_layer_holds_no_macos_metadata_entries(tmp_path: Path) -> None:
    """A source file with an extended attribute adds no ``._`` entry to the layer tar.

    macOS tar writes an AppleDouble ``._`` entry for each file that has an extended attribute.
    macOS can tag new files with ``com.apple.provenance``, so these entries came and went.
    """
    clone = _clone_with_package(
        tmp_path, 'COPY pkg/ /opt/a/\nENTRYPOINT ["python3", "/opt/a/main.py"]\n'
    )
    _set_extended_attribute(clone / "pkg/main.py")

    proc, output, _ = _stage_layer(tmp_path, clone, "Dockerfile")

    assert proc.returncode == 0, proc.stderr
    with tarfile.open(output / "layer.tar") as archive:
        names = [PurePosixPath(name) for name in archive.getnames()]
    assert [name for name in names if name.name.startswith("._")] == []
    assert PurePosixPath("opt/a/main.py") in names


@pytest.mark.parametrize(
    "steps,message",
    [
        ("RUN pip install gsplat\n", "Unsupported instruction"),
        ("COPY --chown=1000:1000 pkg/ /opt/a/\n", "Only COPY <source> <destination>"),
        ("COPY pkg/ opt/a/\n", "must be absolute"),
        ("COPY ../pkg/ /opt/a/\n", "inside the context"),
        ("COPY pkg/ /opt/../etc/\n", "must not contain .."),
        ("ENTRYPOINT python3 /opt/a/main.py\n", "exec form"),
        ('ENTRYPOINT ["python3", "/opt/a/main.py,x"]\n', "exec form"),
        ("", "must set an exec-form ENTRYPOINT"),
    ],
)
def test_runtime_layer_refuses_steps_that_crane_cannot_reproduce(tmp_path, steps, message):
    """A step outside plain COPY and exec-form ENTRYPOINT would change the image unseen.

    crane splits ``--entrypoint`` at commas, so an argument with a comma is refused.
    """
    entrypoint = 'ENTRYPOINT ["python3", "/opt/a/main.py"]\n' if steps else ""
    clone = _clone_with_package(tmp_path, f"COPY pkg/ /opt/a/\n{entrypoint}{steps}")

    proc, output, _ = _stage_layer(tmp_path, clone, "Dockerfile")

    assert proc.returncode == 2
    assert message in proc.stderr
    assert not (output / "layer.tar").exists()
