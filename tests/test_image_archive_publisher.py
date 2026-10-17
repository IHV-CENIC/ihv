"""Tests for the canonical Docker-archive registry publisher."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import shlex
import sys

import pytest
import yaml


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PUBLISHER = REPOSITORY_ROOT / "k8s/images/publish_image_archive.sh"


def _write_executable(path: Path, source: str) -> None:
    """Write one executable test double."""

    path.write_text(source, encoding="utf-8")
    path.chmod(0o755)


def test_publisher_retries_the_shared_bounded_skopeo_contract(tmp_path: Path) -> None:
    """Serialize, precompute, and retry archive uploads through one owner."""

    archive = tmp_path / "image.tar"
    auth_file = tmp_path / "config.json"
    archive.touch()
    auth_file.write_text("{}\n", encoding="utf-8")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    attempts = tmp_path / "attempts"
    arguments = tmp_path / "arguments"
    _write_executable(
        fake_bin / "timeout",
        """#!/bin/sh
count=0
test ! -f "$ATTEMPTS" || count="$(cat "$ATTEMPTS")"
count=$((count + 1))
printf '%s' "$count" >"$ATTEMPTS"
printf '%s\\n' "$*" >>"$ARGUMENTS"
test "$count" -gt 1
""",
    )

    environment = os.environ.copy()
    environment.update(
        {
            "PATH": f"{fake_bin}:{environment['PATH']}",
            "ATTEMPTS": str(attempts),
            "ARGUMENTS": str(arguments),
            "IMAGE_ARCHIVE_PATH": str(archive),
            "IMAGE_ARCHIVE_REFERENCE": "source.example/image:build",
            "DESTINATION_IMAGE": "registry.example/image:release",
            "REGISTRY_AUTH_FILE": str(auth_file),
            "IMAGE_PUBLISH_RETRY_DELAY": "0",
        }
    )

    result = subprocess.run(
        ["sh", str(PUBLISHER)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )

    assert result.returncode == 0, result.stderr
    assert attempts.read_text(encoding="utf-8") == "2"
    invocation = arguments.read_text(encoding="utf-8")
    assert "--dest-precompute-digests" in invocation
    assert "--image-parallel-copies=1" in invocation
    assert "--dest-compress" not in invocation
    assert "docker-archive:" in invocation
    assert ":source.example/image:build" in invocation
    assert "docker://registry.example/image:release" in invocation
    assert "Retrying image publication with reusable digests" in result.stderr
    assert "OK: image publication complete" in result.stdout


def test_publisher_fails_before_upload_when_required_inputs_are_missing() -> None:
    """Reject incomplete publisher configuration before invoking Skopeo."""

    result = subprocess.run(
        ["sh", str(PUBLISHER)],
        check=False,
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
    )

    assert result.returncode == 2
    assert "IMAGE_ARCHIVE_PATH" in result.stderr


@pytest.mark.parametrize("chunk_count", [1, 2])
def test_mcp_budget_allows_healthy_multichunk_publication(tmp_path, chunk_count):
    """Exercise the configured timeout through the real chunked publisher owner."""
    template = yaml.safe_load(
        (REPOSITORY_ROOT / "mcp/k8s/build-mcp-image.kaniko.job.yaml").read_text()
    )
    container = next(
        c
        for c in template["spec"]["template"]["spec"]["containers"]
        if c["name"] == "image-publish"
    )
    budget = next(
        v["value"] for v in container["env"] if v["name"] == "IMAGE_PUBLISH_ATTEMPT_TIMEOUT"
    )
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    chunked = fake_bin / "publish-chunks"
    _write_executable(
        chunked,
        f"#!{sys.executable}\n"
        "import os, time\n"
        "for chunk in range(int(os.environ['TEST_CHUNK_COUNT'])):\n"
        "    time.sleep(40 / 30)\n"
        "    print('Uploaded healthy chunk', chunk + 1, flush=True)\n",
    )
    _write_executable(fake_bin / "skopeo", "#!/bin/sh\nexit 0\n")
    _write_executable(
        fake_bin / "timeout",
        f"#!{sys.executable}\n"
        "import os, signal, subprocess, sys\n"
        "duration = sys.argv[3]\n"
        "minutes = int(duration[:-1]) * (60 if duration[-1] == 'h' else 1)\n"
        "process = subprocess.Popen(sys.argv[4:], start_new_session=True)\n"
        "try:\n"
        "    process.communicate(timeout=minutes / 30)\n"
        "except subprocess.TimeoutExpired:\n"
        "    os.killpg(process.pid, signal.SIGKILL)\n"
        "    process.communicate()\n"
        "    raise SystemExit(124)\n"
        "raise SystemExit(process.returncode)\n",
    )
    # Scale one logical minute to 1/30 second. Two healthy chunks need 80 logical minutes.
    original = PUBLISHER.read_text()
    needle = "directory_publisher=/usr/local/bin/publish-image-directory-chunks"
    replacement = f"directory_publisher={shlex.quote(str(chunked))}"
    assert original.count(needle) == 1
    source = original.replace(needle, replacement)
    assert source != original and source.replace(replacement, needle) == original
    publisher = tmp_path / "publisher.sh"
    _write_executable(publisher, source)
    archive = tmp_path / "image.tar"
    archive.touch()
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "IMAGE_ARCHIVE_PATH": str(archive),
        "REGISTRY_AUTH_FILE": str(auth),
        "DESTINATION_IMAGE": "registry.example/fixture:budget",
        "IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES": "0",
        "IMAGE_PUBLISH_ATTEMPTS": "1",
        "IMAGE_PUBLISH_RETRY_TIMES": "1",
        "IMAGE_PUBLISH_PARALLEL_COPIES": "1",
        "IMAGE_PUBLISH_ATTEMPT_TIMEOUT": budget,
        "IMAGE_PUBLISH_TMPDIR": str(tmp_path / "publisher-tmp"),
        "TEST_CHUNK_COUNT": str(chunk_count),
    }
    result = subprocess.run(
        ["sh", str(publisher)], env=env, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.count("Uploaded healthy chunk") == chunk_count
    assert "OK: image publication complete" in result.stdout
