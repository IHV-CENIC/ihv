"""Exercise complete file receipts, retained versions and copy ownership."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from storage.recovery import shared_media_mirror as mirror


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "source"
    (root / "IHV/SORTED/empty").mkdir(parents=True)
    (root / "IHV_UPLOAD").mkdir()
    for name, content in {
        "IHV/SORTED/image.dat": b"image original",
        "IHV_UPLOAD/# retained.txt": b"hash name",
        "IHV_UPLOAD/; retained.txt": b"semicolon name",
        "IHV_UPLOAD/ leading and trailing ": b"spaces",
        "IHV_UPLOAD/zero": b"",
    }.items():
        (root / name).write_bytes(content)
    return root


@pytest.fixture(autouse=True)
def real_rclone() -> None:
    assert shutil.which("rclone"), "The native file-copy tests require rclone."


def copy(source: Path, destination: Path) -> dict:
    return mirror.copy_media(
        source, destination, minimum_files=1, minimum_bytes=1, reserve_bytes=0, bwlimit="off"
    )


def test_complete_copy_independent_readback_and_retained_versions(source, tmp_path):
    destination = tmp_path / "east"
    first = copy(source, destination)
    assert first["files"] == 5 and first["bytes"] == sum(
        p.stat().st_size for p in source.rglob("*") if p.is_file()
    )
    assert (destination / "IHV/SORTED/empty").is_dir()
    changed = source / "IHV/SORTED/image.dat"
    changed.write_bytes(b"image replacement")
    removed = source / "IHV_UPLOAD/# retained.txt"
    removed.unlink()
    second = copy(source, destination)
    assert second["files"] == 4
    assert (destination / "IHV_UPLOAD/# retained.txt").read_bytes() == b"hash name"
    assert any(
        p.read_bytes() == b"image original"
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )
    shutil.rmtree(source)
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=second["receipt_sha256"])[
            "verified_files"
        ]
        == 4
    )
    receipt = json.loads((destination / second["receipt"]).read_text())
    assert (
        receipt["files"]["IHV/SORTED/image.dat"]["sha256"]
        == hashlib.sha256(b"image replacement").hexdigest()
    )


def test_corrupt_destination_fails_independent_readback(source, tmp_path):
    destination = tmp_path / "east"
    result = copy(source, destination)
    (destination / "IHV/SORTED/image.dat").write_bytes(b"corrupted")
    with pytest.raises((ValueError, RuntimeError, subprocess.CalledProcessError)):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


def test_copy_failure_preserves_previous_success(source, tmp_path, monkeypatch):
    destination = tmp_path / "east"
    copy(source, destination)
    pointer = (destination / ".ihv-mirror/latest-success.json").read_bytes()
    original = mirror.run_rclone

    def fail(command, **kwargs):
        if command[0] == "copy":
            raise subprocess.CalledProcessError(7, command)
        return original(command, **kwargs)

    monkeypatch.setattr(mirror, "run_rclone", fail)
    with pytest.raises(subprocess.CalledProcessError):
        copy(source, destination)
    assert (destination / ".ihv-mirror/latest-success.json").read_bytes() == pointer


def test_changed_source_never_publishes_success(source, tmp_path, monkeypatch):
    destination = tmp_path / "east"
    original = mirror.run_rclone

    def mutate(command, **kwargs):
        out = original(command, **kwargs)
        if command[0] == "hashsum":
            (source / "IHV/SORTED/image.dat").write_bytes(b"changed during receipt")
        return out

    monkeypatch.setattr(mirror, "run_rclone", mutate)
    with pytest.raises(RuntimeError, match="Source changed"):
        copy(source, destination)
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


def test_missing_checksum_result_never_publishes_success(source, tmp_path, monkeypatch):
    destination = tmp_path / "east"
    original = mirror.run_rclone

    def omit(command, **kwargs):
        out = original(command, **kwargs)
        if command[0] == "checksum":
            report = Path(command[command.index("--combined") + 1])
            report.write_text("".join(report.read_text().splitlines(keepends=True)[:-1]))
        return out

    monkeypatch.setattr(mirror, "run_rclone", omit)
    with pytest.raises(RuntimeError, match="comparison"):
        copy(source, destination)
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


@pytest.mark.parametrize("kind", ["link", "newline", "fifo"])
def test_unsupported_entries_fail_before_destination_writes(source, tmp_path, kind):
    import os

    if kind == "link":
        (source / "link").symlink_to(source / "IHV")
    elif kind == "newline":
        (source / "line\nbreak").write_bytes(b"unsupported")
    else:
        os.mkfifo(source / "fifo")
    destination = tmp_path / "east"
    with pytest.raises(ValueError):
        copy(source, destination)
    assert not (destination / "IHV").exists()


def test_source_floor_and_reserve_fail_before_copy(source, tmp_path):
    destination = tmp_path / "east"
    with pytest.raises(ValueError, match="floor"):
        mirror.copy_media(
            source,
            destination,
            minimum_files=100,
            minimum_bytes=1,
            reserve_bytes=0,
            bwlimit="off",
        )
    with pytest.raises(RuntimeError, match="space"):
        mirror.copy_media(
            source,
            destination,
            minimum_files=1,
            minimum_bytes=1,
            reserve_bytes=10**20,
            bwlimit="off",
        )
    assert not (destination / ".ihv-mirror/latest-success.json").exists()


def test_lock_rejects_second_writer_and_survives_inherited_child(tmp_path):
    destination = tmp_path / "east"
    with mirror.destination_lock(destination, shared=False) as lock:
        with pytest.raises(BlockingIOError):
            with mirror.destination_lock(destination, shared=False):
                pass
        child = subprocess.Popen(
            [sys.executable, "-c", "import time;time.sleep(1)"], pass_fds=(lock.fileno(),)
        )
    try:
        with pytest.raises(BlockingIOError):
            with mirror.destination_lock(destination, shared=False):
                pass
    finally:
        child.wait(timeout=5)
    with mirror.destination_lock(destination, shared=False):
        pass


def test_readback_rejects_tampered_or_unsafe_receipt(source, tmp_path):
    destination = tmp_path / "east"
    result = copy(source, destination)
    path = destination / result["receipt"]
    receipt = json.loads(path.read_text())
    receipt["files"]["../outside"] = {"size": 0, "sha256": "0" * 64}
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])


def test_deployed_copy_and_readback_keep_independent_mounts():
    docs = list(
        yaml.safe_load_all(Path("storage/k8s/ihv-data-cephfs-east-mirror.yaml").read_text())
    )
    claim = next(d for d in docs if d["kind"] == "PersistentVolumeClaim")
    assert claim["metadata"]["name"] == "ihv-data-cephfs-east-v1"
    assert claim["spec"]["storageClassName"] == "rook-cephfs-east"
    assert claim["spec"]["resources"]["requests"]["storage"] == "10Ti"
    cron = next(d for d in docs if d["kind"] == "CronJob")
    assert cron["spec"]["concurrencyPolicy"] == "Forbid"
    assert cron["spec"]["suspend"] is True
    spec = cron["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert spec["automountServiceAccountToken"] is False
    volumes = {v["name"]: v for v in spec["volumes"]}
    assert volumes["source"]["persistentVolumeClaim"] == {
        "claimName": "ihv-data-cephfs-west-v1",
        "readOnly": True,
    }
    reader = yaml.safe_load(
        Path("storage/k8s/ihv-data-cephfs-east-readback.job.yaml").read_text()
    )
    reader_spec = reader["spec"]["template"]["spec"]
    assert reader_spec["automountServiceAccountToken"] is False
    claims = [
        v["persistentVolumeClaim"]
        for v in reader_spec["volumes"]
        if "persistentVolumeClaim" in v
    ]
    assert claims == [{"claimName": "ihv-data-cephfs-east-v1", "readOnly": True}]


def test_existing_pacific_paths_update_without_moving_or_deleting_old_files(source, tmp_path):
    destination = tmp_path / "pacific"
    (destination / "IHV/SORTED").mkdir(parents=True)
    old = destination / "IHV/SORTED/image.dat"
    old.write_bytes(b"previous Pacific version")
    legacy = destination / "retained-legacy-only.dat"
    legacy.write_bytes(b"preserve")
    copy(source, destination)
    assert old.read_bytes() == b"image original"
    assert legacy.read_bytes() == b"preserve"
    assert not (destination / "current").exists()
    assert any(
        p.read_bytes() == b"previous Pacific version"
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )


def test_same_size_corruption_with_preserved_mtime_is_repaired_and_retained(source, tmp_path):
    import os

    destination = tmp_path / "east"
    copy(source, destination)
    path = destination / "IHV/SORTED/image.dat"
    before = path.stat()
    corrupt = b"x" * before.st_size
    path.write_bytes(corrupt)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    result = copy(source, destination)
    assert path.read_bytes() == b"image original"
    assert any(
        p.read_bytes() == corrupt
        for p in (destination / ".ihv-mirror/versions").rglob("image.dat")
    )
    assert (
        mirror.verify_media(destination, expected_receipt_sha256=result["receipt_sha256"])[
            "verified_files"
        ]
        == 5
    )


def test_reserved_source_control_path_fails_before_copy(source, tmp_path):
    (source / ".ihv-mirror").mkdir()
    with pytest.raises(ValueError):
        copy(source, tmp_path / "east")


def test_pacific_uses_existing_claim_and_both_regional_schedules_are_daily():
    docs = list(
        yaml.safe_load_all(Path("storage/k8s/ihv-data-cephfs-pacific-mirror.yaml").read_text())
    )
    assert not any(d["kind"] == "PersistentVolumeClaim" for d in docs)
    pacific = next(d for d in docs if d["kind"] == "CronJob")
    for region, claim in [("east", "ihv-data-cephfs-east-v1"), ("pacific", "ihv-data-cephfs")]:
        cron = next(
            d
            for d in yaml.safe_load_all(
                Path(f"storage/k8s/ihv-data-cephfs-{region}-mirror.yaml").read_text()
            )
            if d["kind"] == "CronJob"
        )
        assert cron["spec"]["schedule"] == "13 10 * * *"
        assert cron["spec"]["timeZone"] == "Etc/UTC"
        assert cron["spec"]["concurrencyPolicy"] == "Forbid"
        spec = cron["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        assert next(v for v in spec["volumes"] if v["name"] == "mirror")[
            "persistentVolumeClaim"
        ] == {"claimName": claim}
        reader = yaml.safe_load(
            Path(f"storage/k8s/ihv-data-cephfs-{region}-readback.job.yaml").read_text()
        )
        assert [
            v["persistentVolumeClaim"]
            for v in reader["spec"]["template"]["spec"]["volumes"]
            if "persistentVolumeClaim" in v
        ] == [{"claimName": claim, "readOnly": True}]
    assert pacific["metadata"]["name"] == "ihv-data-mirror-pacific"
