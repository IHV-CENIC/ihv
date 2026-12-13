"""Tests for the canonical Docker-archive registry publisher."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import shlex
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PUBLISHER = REPOSITORY_ROOT / "k8s/images/publish_image_archive.sh"


def _write_executable(path: Path, source: str) -> None:
    """Write one executable test double."""

    write_executable(path, source)


def _archive_inputs(tmp_path: Path) -> dict[str, str]:
    """Create an empty archive and auth file, and return the publisher variables for them."""

    archive = tmp_path / "image.tar"
    archive.touch()
    auth = tmp_path / "auth.json"
    auth.write_text("{}\n", encoding="utf-8")
    return {"IMAGE_ARCHIVE_PATH": str(archive), "REGISTRY_AUTH_FILE": str(auth)}


def _chunked_publisher(tmp_path: Path, chunk_command: Path) -> Path:
    """Copy the publisher with a test double in place of its chunked directory publisher."""

    original = PUBLISHER.read_text(encoding="utf-8")
    needle = "directory_publisher=/usr/local/bin/publish-image-directory-chunks"
    assert original.count(needle) == 1
    publisher = tmp_path / "publisher.sh"
    replacement = f"directory_publisher={shlex.quote(str(chunk_command))}"
    _write_executable(publisher, original.replace(needle, replacement))
    return publisher


def test_publisher_retries_the_shared_bounded_skopeo_contract(tmp_path: Path) -> None:
    """Serialize, precompute, and retry archive uploads through one owner."""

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
            **_archive_inputs(tmp_path),
            "IMAGE_ARCHIVE_REFERENCE": "source.example/image:build",
            "DESTINATION_IMAGE": "registry.example/image:release",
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


@pytest.mark.parametrize(("chunk_count", "exit_code"), [(1, 0), (2, 0), (4, 124)])
def test_mcp_budget_fits_two_healthy_chunks_but_not_four(tmp_path, chunk_count, exit_code):
    """Check the configured attempt budget against healthy chunks through the real publisher.

    Each healthy chunk takes 40 logical minutes. The fake chunk publisher writes those minutes
    to a ledger, and the fake ``timeout`` ends with 124 when the ledger passes the duration
    that the publisher gave it. Logical minutes keep the check free of wall-clock load.
    """
    template = yaml.safe_load(
        (REPOSITORY_ROOT / "k8s/jobs/build-support-image.job.yaml").read_text()
    )
    container = next(
        c for c in pod_spec_of(template)["containers"] if c["name"] == "image-publish"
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
        "import os\n"
        "for chunk in range(int(os.environ['TEST_CHUNK_COUNT'])):\n"
        "    with open(os.environ['TEST_MINUTE_LEDGER'], 'a') as ledger:\n"
        "        ledger.write('40\\n')\n"
        "    print('Uploaded healthy chunk', chunk + 1, flush=True)\n",
    )
    _write_executable(fake_bin / "skopeo", "#!/bin/sh\nexit 0\n")
    _write_executable(
        fake_bin / "timeout",
        f"#!{sys.executable}\n"
        "import os, subprocess, sys\n"
        "duration = sys.argv[3]\n"
        "budget = int(duration[:-1]) * (60 if duration[-1] == 'h' else 1)\n"
        "ledger = os.environ['TEST_MINUTE_LEDGER']\n"
        "if os.path.exists(ledger):\n"
        "    os.remove(ledger)\n"
        "returncode = subprocess.run(sys.argv[4:]).returncode\n"
        "used = 0\n"
        "if os.path.exists(ledger):\n"
        "    with open(ledger) as minutes:\n"
        "        used = sum(int(line) for line in minutes)\n"
        "raise SystemExit(124 if used > budget else returncode)\n",
    )
    publisher = _chunked_publisher(tmp_path, chunked)
    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        **_archive_inputs(tmp_path),
        "DESTINATION_IMAGE": "registry.example/fixture:budget",
        "IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES": "0",
        "IMAGE_PUBLISH_ATTEMPTS": "1",
        "IMAGE_PUBLISH_RETRY_TIMES": "1",
        "IMAGE_PUBLISH_PARALLEL_COPIES": "1",
        "IMAGE_PUBLISH_ATTEMPT_TIMEOUT": budget,
        "IMAGE_PUBLISH_TMPDIR": str(tmp_path / "publisher-tmp"),
        "TEST_CHUNK_COUNT": str(chunk_count),
        "TEST_MINUTE_LEDGER": str(tmp_path / "logical-minutes"),
    }
    result = subprocess.run(
        ["sh", str(publisher)], env=env, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == exit_code, result.stdout + result.stderr
    assert result.stdout.count("Uploaded healthy chunk") == chunk_count
    assert ("OK: image publication complete" in result.stdout) == (exit_code == 0)


def test_chunked_attempt_receives_the_deadline_of_its_time_limit(tmp_path: Path) -> None:
    """Give each chunked attempt the epoch second at which its time limit stops it."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    chunked = fake_bin / "publish-chunks"
    _write_executable(
        chunked, '#!/bin/sh\necho "$(date +%s) ${IMAGE_PUBLISH_ATTEMPT_DEADLINE}"\n'
    )
    _write_executable(fake_bin / "skopeo", "#!/bin/sh\nexit 0\n")
    # Run the command that follows the signal, grace period, and duration arguments.
    _write_executable(fake_bin / "timeout", '#!/bin/sh\nshift 3\nexec "$@"\n')
    environment = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        **_archive_inputs(tmp_path),
        "DESTINATION_IMAGE": "registry.example/fixture:deadline",
        "IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES": "0",
        "IMAGE_PUBLISH_ATTEMPT_TIMEOUT": "2h",
        "IMAGE_PUBLISH_TMPDIR": str(tmp_path / "publisher-tmp"),
    }

    result = subprocess.run(
        ["sh", str(_chunked_publisher(tmp_path, chunked))],
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    now, deadline = (int(value) for value in result.stdout.splitlines()[0].split())
    assert 7195 <= deadline - now <= 7200


@pytest.mark.parametrize("attempt_timeout", ["1.5h", "0m", "08m", "2w"])
def test_publisher_rejects_an_attempt_timeout_that_is_not_whole_units(
    tmp_path: Path, attempt_timeout: str
) -> None:
    """Reject a time limit from which the publisher cannot compute an attempt deadline."""

    environment = {
        "PATH": os.environ["PATH"],
        **_archive_inputs(tmp_path),
        "DESTINATION_IMAGE": "registry.example/fixture:timeout",
        "IMAGE_PUBLISH_ATTEMPT_TIMEOUT": attempt_timeout,
        "IMAGE_PUBLISH_TMPDIR": str(tmp_path / "publisher-tmp"),
    }

    result = subprocess.run(
        ["sh", str(PUBLISHER)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 2
    expected = "IMAGE_PUBLISH_ATTEMPT_TIMEOUT must be a positive whole N, Ns, Nm, Nh, or Nd"
    assert f"{expected}: {attempt_timeout}" in result.stderr
