"""Keep the WAL-G image install to the pinned release archive and binary."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import tarfile

import pytest

from storage.recovery.walg import install_walg

ROOT = Path(__file__).resolve().parents[4]
DOCKERFILE = ROOT / "storage/recovery/walg/Dockerfile.wal-g"


def _archive(path: Path, payload: bytes, member: str = install_walg.MEMBER) -> Path:
    with tarfile.open(path, "w:gz") as bundle:
        info = tarfile.TarInfo(member)
        info.size = len(payload)
        bundle.addfile(info, io.BytesIO(payload))
    return path


@pytest.fixture
def pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a fake release archive and pin both of its hashes."""
    payload = b"#!/bin/sh\necho wal-g\n"
    archive = _archive(tmp_path / "wal-g.tar.gz", payload)
    monkeypatch.setattr(
        install_walg, "ARCHIVE_SHA256", hashlib.sha256(archive.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(install_walg, "BINARY_SHA256", hashlib.sha256(payload).hexdigest())
    return archive


def test_a_pinned_archive_installs_an_executable_binary(pinned: Path, tmp_path: Path) -> None:
    """A release archive and binary with the pinned hashes install one executable file."""
    target = tmp_path / "bin" / "wal-g"
    target.parent.mkdir()

    install_walg.install(pinned, target)

    assert target.read_bytes() == b"#!/bin/sh\necho wal-g\n"
    assert target.stat().st_mode & 0o777 == 0o755
    assert sorted(path.name for path in target.parent.iterdir()) == ["wal-g"]


def test_an_archive_with_another_hash_installs_nothing(
    pinned: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An archive whose hash differs stops the build before it writes any file."""
    monkeypatch.setattr(install_walg, "ARCHIVE_SHA256", "0" * 64)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    with pytest.raises(SystemExit, match="release archive has an unexpected SHA-256"):
        install_walg.install(pinned, bin_dir / "wal-g")

    assert list(bin_dir.iterdir()) == []


def test_a_binary_with_another_hash_leaves_no_file(
    pinned: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A binary whose hash differs stops the build and leaves no partial file."""
    monkeypatch.setattr(install_walg, "BINARY_SHA256", "0" * 64)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    with pytest.raises(SystemExit, match="binary has an unexpected SHA-256"):
        install_walg.install(pinned, bin_dir / "wal-g")

    assert list(bin_dir.iterdir()) == []


def test_an_archive_without_the_binary_installs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An archive without the expected member stops the build with a clear message."""
    archive = _archive(tmp_path / "wal-g.tar.gz", b"x", member="README.md")
    monkeypatch.setattr(
        install_walg, "ARCHIVE_SHA256", hashlib.sha256(archive.read_bytes()).hexdigest()
    )

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    with pytest.raises(SystemExit, match="has no binary"):
        install_walg.install(archive, bin_dir / "wal-g")

    assert list(bin_dir.iterdir()) == []


def test_the_image_checks_the_version_that_the_script_pins() -> None:
    """The Dockerfile's version check names the release that the script downloads."""
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")

    assert f"wal-g --version | grep -F '{install_walg.VERSION}'" in dockerfile
    assert install_walg.VERSION in install_walg.URL


def test_the_image_uses_the_postgres_base_of_the_alert_audit_image() -> None:
    """The image uses the same pinned PostgreSQL base as the alert-audit image."""

    def base(path: Path) -> str:
        match = re.search(r"^FROM (\S+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
        assert match is not None
        return match.group(1)

    assert base(DOCKERFILE) == base(ROOT / "k8s/monitoring/Dockerfile.alert-audit-postgres")
    assert "@sha256:" in base(DOCKERFILE)
