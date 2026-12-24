"""The node exclusion publish uses the registry, its manifests, and its tools from HEAD."""

from __future__ import annotations

import gzip
import json
import os
from collections.abc import Callable
from pathlib import Path
import subprocess

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST, REGISTRY, ROOT, load_manifest
from k8s.nodes.live_drift import consumer_index
from tests.support.git_repository_support import isolated_git_repository
from tests.support.shell_script_test_support import (
    recorded_kubectl_calls,
    write_recording_kubectl,
)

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
    record = tmp_path / "kubectl"
    commands = write_recording_kubectl(record)

    result = subprocess.run(
        ["bash", str(root / SCRIPT)],
        env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"},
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
    calls = [call["args"][:2] for call in recorded_kubectl_calls(record)]
    create = [["-n", "ihv-cenic"], ["apply", "-f"], ["-n", "nrp-thingsboard"], ["apply", "-f"]]
    assert calls == create
