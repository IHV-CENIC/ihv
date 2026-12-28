"""The node exclusion publish uses the registry, its manifests, and its tools from HEAD."""

from __future__ import annotations

import ast
import gzip
import json
import os
from collections.abc import Callable
from pathlib import Path
import re
import subprocess
import sys

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST, REGISTRY, ROOT, load_manifest
from k8s.nodes.live_drift import consumer_index, published_paths
from tests.support.git_repository_support import isolated_git_repository
from tests.support.shell_script_test_support import write_executable

SCRIPT = "k8s/nodes/publish_node_exclusions.sh"
TOOLS = ["k8s/nodes/cluster_node_exclusions.py", "k8s/nodes/live_drift.py"]


def break_tools(root: Path, targets: list[str]) -> None:
    """Make each working tool exit at once with its own status."""

    for number, tool in enumerate(TOOLS, 8):
        (root / tool).write_text(f"raise SystemExit({number})\n")


def edit_registry(root: Path, targets: list[str]) -> None:
    """Add a blank line to the working registry."""

    (root / REGISTRY).write_text(MANIFEST.read_text() + "\n")


def edit_target(root: Path, targets: list[str]) -> None:
    """Add a comment to the first working manifest that the registry renders."""

    with (root / targets[0]).open("a") as target:
        target.write("# a working edit\n")


@pytest.mark.parametrize("edit", [break_tools, edit_registry, edit_target])
def test_the_publish_reads_head_and_warns_about_working_edits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: Callable[[Path, list[str]], None]
) -> None:
    """A working edit of the registry, a manifest, or the tools does not go live.

    The publish copies the registry, its targets, and the two tools from HEAD, so the check
    and the index run the committed code on the committed files. Each edit gets the warning.
    """

    targets = json.loads(MANIFEST.read_text())["targets"]
    names = [SCRIPT, str(REGISTRY), *TOOLS, *targets]
    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo", {name: (ROOT / name).read_text() for name in names}
    )
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
    subprocess.run(["git", "-C", str(root), *identity, "commit", "-q", "-m", "m"], check=True)
    edit(root, targets)
    record = tmp_path / "published"

    # As in CI, only the checkout interpreter has PyYAML. PATH has the standard library.
    python = root / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    write_executable(python, f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    write_executable(tmp_path / "python3", f'#!/bin/sh\nexec "{sys.executable}" -S "$@"\n')
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)

    result = subprocess.run(
        ["bash", str(root / SCRIPT), "--export", str(record)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "differs from HEAD. We publish HEAD." in result.stderr
    published = gzip.decompress((record / "cluster-node-exclusions.json.gz").read_bytes())
    assert published.decode() == MANIFEST.read_text()
    consumers = gzip.decompress((record / "cluster-node-consumers.json.gz").read_bytes())
    assert json.loads(consumers) == consumer_index(load_manifest(MANIFEST), ROOT)

    assert "configmap" not in (root / SCRIPT).read_text().lower()


def _published_tools() -> list[str]:
    """Return the tool files of a live publish, as the script expands its two lists."""

    text = (ROOT / SCRIPT).read_text()
    lists = re.findall(r"(?ms)^\s*tools\+?=\(.*?\)$", text)
    assert len(lists) == 2, lists
    script = "\n".join(lists) + '\nprintf "%s\\n" "${tools[@]}"\n'
    return subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, check=True
    ).stdout.split()


def _module_level(body: list[ast.stmt]) -> list[ast.stmt]:
    """Return the statements of a module body, with those of its ``if`` and ``try`` blocks."""

    found: list[ast.stmt] = []
    for node in body:
        found.append(node)
        if isinstance(node, ast.If):
            found += _module_level(node.body + node.orelse)
        elif isinstance(node, ast.Try):
            handlers = [line for handler in node.handlers for line in handler.body]
            found += _module_level(node.body + handlers + node.orelse + node.finalbody)
    return found


def _local_imports(path: Path) -> set[str]:
    """Return the repository files that one module imports when Python loads it.

    An import in a function body runs only on its path, so the scan reads the module body,
    with its ``if`` and ``try`` blocks.
    """

    found = set()
    for node in _module_level(ast.parse(path.read_text(encoding="utf-8")).body):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            modules = [f"{node.module}.{alias.name}" for alias in node.names] + [node.module]
        else:
            continue
        for module in modules:
            candidate = Path(*module.split(".")).with_suffix(".py")
            if (ROOT / candidate).is_file():
                found.add(str(candidate))
    return found


def test_the_live_publish_copies_each_module_that_its_tools_import() -> None:
    """The live publish runs in a tree of only its listed files, so each import is listed.

    The script runs three modules with ``python -m``. Each repository module that they import,
    at any depth, must be in the list. On December 28, 2026, ``reader_pod`` began to import
    ``k8s/nodes/region_rules.py``, which the list lacked, and the publish stopped with
    ``ModuleNotFoundError``.
    """

    tools = _published_tools()
    entries = re.findall(r'"\$python" -m ([\w.]+)', (ROOT / SCRIPT).read_text())
    assert len(entries) == 3, entries
    pending = [str(Path(*entry.split(".")).with_suffix(".py")) for entry in entries]
    reached: set[str] = set()
    while pending:
        module = pending.pop()
        if module not in reached:
            reached.add(module)
            pending.extend(_local_imports(ROOT / module))
    assert sorted(reached - set(tools)) == []


def test_running_reader_sees_a_new_pair_without_a_restart(tmp_path):
    """Opening the original paths again sees both new files. Staging never changes them."""

    from k8s.nodes.registry_files import activate, stage

    files = {
        "cluster-node-exclusions.json.gz": b"first",
        "cluster-node-consumers.json.gz": b"one",
    }
    initial = stage(tmp_path, files)
    activate(tmp_path, initial, None)
    paths = [tmp_path / name for name in files]
    assert [p.read_bytes() for p in paths] == list(files.values())
    changed = dict(zip(files, [b"second", b"two"], strict=True))
    newer = stage(tmp_path, changed)
    assert [p.read_bytes() for p in paths] == list(files.values())
    pinned = published_paths(paths[0], paths[1])
    activate(tmp_path, newer, initial)
    assert [p.read_bytes() for p in pinned] == list(files.values())
    assert [p.read_bytes() for p in paths] == list(changed.values())
    with pytest.raises(ValueError, match="changed"):
        activate(tmp_path, initial, initial)
    assert stage(tmp_path, changed) == newer
    activate(tmp_path, initial, newer)
    assert [p.read_bytes() for p in paths] == list(files.values())


def test_existing_unmanaged_file_cannot_be_replaced(tmp_path):
    """The writer refuses unexpected data even at a known path."""

    from k8s.nodes.registry_files import stage

    existing = tmp_path / "cluster-node-consumers.json.gz"
    existing.write_text("unrelated")
    with pytest.raises(ValueError):
        stage(tmp_path, {existing.name: b"replacement"})
    assert existing.read_text() == "unrelated"


@pytest.mark.parametrize("fail_stage", [False, True])
def test_both_claims_stage_before_either_pointer_moves(tmp_path, monkeypatch, fail_stage):
    """Run the actual streamed code locally. A failed stage leaves no active partial pair."""

    from k8s.nodes import publish_registry as publisher, registry_files
    from common.io import kubectl

    monkeypatch.setattr(kubectl, "enable_access", lambda: None)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(publisher, "check_target", lambda request: None)
    namespaces = ["first", "second"]
    stopped = []
    volumes = {ns: tmp_path / f"claim-{ns}" for ns in namespaces}
    for path in volumes.values():
        path.mkdir()
    for name in registry_files.FILES:
        (tmp_path / name).write_bytes(gzip.compress(name.encode()))

    def start(request, out, **kwargs):
        assert request.claim == publisher.CLAIM and request.writable and not request.s3
        assert "@sha256:" in request.image
        out.mkdir()
        (out / "created.json").write_text("{}")
        return 0

    def stop(ns, name, out):
        stopped.append(ns)
        return 0

    def stream(ns, name, code, args, **kwargs):
        assert kwargs["interpreter"] == "python3"
        if ns == "second" and fail_stage:
            return 1
        if "print(stage(root," in code:
            assert all(registry_files.current(path) is None for path in volumes.values())
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-"],
            input=code.replace("'/workspace'", repr(str(volumes[ns]))),
            text=True,
            capture_output=True,
            timeout=15,
            check=True,
        )
        print(proc.stdout, end="")
        return proc.returncode

    monkeypatch.setattr(publisher.reader_pod, "start", start)
    monkeypatch.setattr(publisher.reader_pod, "stop", stop)
    monkeypatch.setattr(publisher.reader_pod, "run_script", stream)
    if fail_stage:
        with pytest.raises(RuntimeError, match="writer failed"):
            publisher.publish(tmp_path, namespaces)
        assert all(registry_files.current(path) is None for path in volumes.values())
    else:
        publisher.publish(tmp_path, namespaces)
        for ns, path in volumes.items():
            assert (
                registry_files.current(path)
                == (tmp_path / ns / "published").read_text().strip()
            )
            for file in registry_files.FILES:
                assert (path / file).read_bytes() == (tmp_path / file).read_bytes()
    assert stopped == ["second", "first"]
