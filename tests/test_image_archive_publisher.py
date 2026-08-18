"""Tests for the canonical Docker-archive registry publisher."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PUBLISHER = REPOSITORY_ROOT / "scripts" / "k8s" / "publish_image_archive.sh"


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
