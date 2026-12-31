"""Check the cgroup memory audit with a fake kubectl and a temporary cgroup folder."""

import os
from pathlib import Path
import subprocess
from tests.support.shell_script_test_support import write_executable

SCRIPT = Path(__file__).resolve().parents[3] / "k8s/diagnostics/prometheus_memory_audit.sh"

# The fake runs the script's own program, with the cgroup path moved to a temporary folder.
# The loop leaves the last argument, the program, in "program".
FAKE_KUBECTL = """#!/bin/sh
echo "$1 $2 $3 $4" >> "$CALLS"
for program; do :; done
sh -c "$(printf '%s' "$program" | sed "s#/sys/fs/cgroup#$CGROUP#g")"
"""


def _run(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    (cgroup / "memory.current").write_text("1000\n")
    (cgroup / "memory.max").write_text("4000\n")
    (cgroup / "memory.stat").write_text("active_file 300\ninactive_file 200\n")
    (cgroup / "memory.events").write_text("low 0\nhigh 0\nmax 3\noom 1\noom_kill 0\n")
    kubectl = tmp_path / "bin/kubectl"
    kubectl.parent.mkdir()
    write_executable(kubectl, FAKE_KUBECTL)
    return subprocess.run(
        ["bash", str(SCRIPT), *arguments],
        env={
            **os.environ,
            "PATH": f"{kubectl.parent}{os.pathsep}{os.environ['PATH']}",
            "CALLS": str(tmp_path / "calls"),
            "CGROUP": str(cgroup),
            "SAMPLE_COUNT": "1",
            "SAMPLE_INTERVAL_SECONDS": "0",
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_each_named_pod_gets_one_row_per_round(tmp_path: Path) -> None:
    """The working set is current memory minus inactive file cache, for each named Pod."""
    result = _run(tmp_path, "example-namespace", "pod-a", "pod-b")
    assert result.returncode == 0, result.stderr
    header, *rows = result.stdout.splitlines()
    assert header.split("\t")[:3] == ["observed_at", "pod", "memory_current_bytes"]
    assert [row.split("\t")[1:] for row in rows] == [
        [pod, "1000", "4000", "200", "800", "2000", "3", "1", "0"]
        for pod in ("pod-a", "pod-b")
    ]
    calls = (tmp_path / "calls").read_text().splitlines()
    assert [call.split()[:4] for call in calls] == [
        ["-n", "example-namespace", "exec", pod] for pod in ("pod-a", "pod-b")
    ]


def test_missing_pod_names_stop_before_kubectl(tmp_path: Path) -> None:
    """A namespace without a Pod is a usage error, and no Pod is read."""
    result = _run(tmp_path, "example-namespace")
    assert result.returncode == 2
    assert "Usage:" in result.stderr
    assert not (tmp_path / "calls").exists()
