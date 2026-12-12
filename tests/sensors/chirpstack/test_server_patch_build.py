"""Each ChirpStack repair build gets a new tag and a receipt that identifies its image."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from tests.support.shell_script_test_support import write_executable

REPO_ROOT = Path(__file__).resolve().parents[3]
BUILD = REPO_ROOT / "sensors/chirpstack/server-patches/build.sh"
UPSTREAM_COMMIT = "9cebc094436f6bb532656c515db15777b3ca8d23"
TAG_PREFIX = "ihv/chirpstack:4.19.2-ihv.3-"

FAKE_GIT = f"""#!{sys.executable}
import os, sys
from pathlib import Path
args = sys.argv[1:]
if args[0] == "clone":
    root = Path(args[-1])
    root.mkdir()
    for part in ("lrwn", "chirpstack/src/integration", "chirpstack/src/gateway/backend",
                 "chirpstack/src/uplink"):
        (root / part).mkdir(parents=True, exist_ok=True)
elif args[0] == "-C" and args[2:] == ["rev-parse", "HEAD"]:
    print("{UPSTREAM_COMMIT}")
elif args[0] == "-C" and args[2] == "apply":
    pass
else:
    raise SystemExit("unexpected git call: " + " ".join(args))
"""

FAKE_DOCKER = f"""#!{sys.executable}
import hashlib, json, os, sys, uuid
from pathlib import Path
args = sys.argv[1:]
state = Path(os.environ["DOCKER_STATE"])
with (state / "calls.jsonl").open("a") as log:
    log.write(json.dumps(args) + "\\n")
def image(tag):
    return state / ("image-" + hashlib.sha256(tag.encode()).hexdigest())
if args[:2] == ["image", "inspect"]:
    tag = args[-1]
    if "--format" not in args:
        exists = os.environ.get("ALL_TAGS_EXIST") == "1" or image(tag).exists()
        raise SystemExit(0 if exists else 1)
    fmt = args[args.index("--format") + 1]
    print(image(tag).read_text() if fmt == "{{{{.Id}}}}" else "linux/arm64")
elif args[0] == "build":
    tag = args[args.index("-t") + 1]
    image(tag).write_text("sha256:" + hashlib.sha256(uuid.uuid4().bytes).hexdigest())
elif args[0] == "save":
    Path(args[args.index("-o") + 1]).write_bytes(("archive of " + args[-1]).encode())
else:
    raise SystemExit("unexpected docker call: " + " ".join(args))
"""


@pytest.fixture
def host(tmp_path: Path) -> dict[str, str]:
    """Put fake git and docker first on PATH and keep the fake Docker state in tmp_path."""
    bin_dir = tmp_path / "bin"
    state = tmp_path / "docker"
    bin_dir.mkdir()
    state.mkdir()
    write_executable(bin_dir / "git", FAKE_GIT)
    write_executable(bin_dir / "docker", FAKE_DOCKER)
    return os.environ | {"PATH": f"{bin_dir}:{os.environ['PATH']}", "DOCKER_STATE": str(state)}


def run_build(source_dir: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(BUILD), str(source_dir)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def docker_calls(env: dict[str, str]) -> list[list[str]]:
    log = Path(env["DOCKER_STATE"]) / "calls.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def tagged_image_id(env: dict[str, str], tag: str) -> str:
    """Return the image ID that the fake Docker holds for this tag."""
    image = Path(env["DOCKER_STATE"]) / ("image-" + hashlib.sha256(tag.encode()).hexdigest())
    return image.read_text()


def receipt_of(source_dir: Path) -> dict[str, str]:
    lines = Path(f"{source_dir}.receipt").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines)


def test_build_writes_a_receipt_that_identifies_the_new_image(
    tmp_path: Path, host: dict[str, str]
) -> None:
    """Tag, save, and record the image ID, platform, archive hash, and build inputs."""
    source_dir = tmp_path / "chirpstack-build-new"
    proc = run_build(source_dir, host)
    assert proc.returncode == 0, proc.stderr

    receipt = receipt_of(source_dir)
    # The README documents the suffix as start time, input hash prefix, and random hex.
    assert receipt["tag"].startswith(TAG_PREFIX)
    started, inputs, random = receipt["tag"].removeprefix(TAG_PREFIX).split("-")
    assert re.fullmatch(r"\d{8}T\d{6}Z", started)
    assert inputs == receipt["patch_inputs_sha256"][:8]
    assert re.fullmatch(r"[0-9a-f]{6}", random)
    builds = [call for call in docker_calls(host) if call[0] == "build"]
    assert builds == [
        ["build", "-f", f"{source_dir}/Dockerfile.ihv", "-t", receipt["tag"], str(source_dir)]
    ]
    assert receipt["image_id"] == tagged_image_id(host, receipt["tag"])
    assert receipt["platform"] == "linux/arm64"
    archive = Path(f"{source_dir}.tar")
    assert receipt["archive"] == str(archive)
    assert receipt["archive_sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert receipt["upstream_commit"] == UPSTREAM_COMMIT
    assert re.fullmatch(r"[0-9a-f]{64}", receipt["patch_inputs_sha256"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", receipt["built_at"])
    assert f"image_id={receipt['image_id']}" in proc.stdout


def test_two_builds_in_a_row_get_different_tags(tmp_path: Path, host: dict[str, str]) -> None:
    """A rebuild of the same inputs never reuses a tag, even within the same second."""
    first, second = tmp_path / "build-a", tmp_path / "build-b"
    assert run_build(first, host).returncode == 0
    proc = run_build(second, host)
    assert proc.returncode == 0, proc.stderr

    assert receipt_of(first)["tag"] != receipt_of(second)["tag"]
    # The second build leaves the first tag on the first image.
    assert tagged_image_id(host, receipt_of(first)["tag"]) == receipt_of(first)["image_id"]


def test_an_existing_tag_stops_the_build_before_the_clone(
    tmp_path: Path, host: dict[str, str]
) -> None:
    """Refuse to move a tag that another image already holds."""
    source_dir = tmp_path / "chirpstack-build-new"
    proc = run_build(source_dir, host | {"ALL_TAGS_EXIST": "1"})

    assert proc.returncode != 0
    assert "already exists" in proc.stderr
    assert not source_dir.exists()
    assert [call for call in docker_calls(host) if call[0] in ("build", "save")] == []


@pytest.mark.parametrize("suffix", [".tar", ".receipt"])
def test_an_existing_output_stops_the_build_before_the_clone(
    tmp_path: Path, host: dict[str, str], suffix: str
) -> None:
    """Keep an earlier archive and receipt instead of writing over them."""
    source_dir = tmp_path / "chirpstack-build-new"
    earlier = Path(f"{source_dir}{suffix}")
    earlier.write_text("earlier build")
    proc = run_build(source_dir, host)

    assert proc.returncode != 0
    assert "already exists" in proc.stderr
    assert earlier.read_text() == "earlier build"
    assert not source_dir.exists()
