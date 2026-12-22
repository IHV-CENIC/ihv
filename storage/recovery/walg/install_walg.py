"""Install the pinned WAL-G release binary into an image at build time.

The image build runs this script once. It downloads the WAL-G release archive, checks the
SHA-256 of the archive and of the binary in it, and writes the binary to ``/usr/local/bin``.
Any difference stops the build.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request

VERSION = "v3.0.10"
URL = f"https://github.com/wal-g/wal-g/releases/download/{VERSION}/wal-g-pg-24.04-amd64.tar.gz"
ARCHIVE_SHA256 = "03ead332e08282be8e57dc10762fd2c418ba6a38262f6e3d096252ef45339fd5"
MEMBER = "wal-g-pg-24.04-amd64"
BINARY_SHA256 = "481204eec9ca4418be345eea39da8dc6ff9cbcb16c7c259294b50477dc62f377"
TARGET = Path("/usr/local/bin/wal-g")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(archive: Path, target: Path = TARGET) -> None:
    """Check the release archive, then write its binary to ``target`` with mode 0755."""
    if _sha256(archive) != ARCHIVE_SHA256:
        raise SystemExit("The WAL-G release archive has an unexpected SHA-256.")
    with tarfile.open(archive) as bundle:
        try:
            member = bundle.extractfile(MEMBER)
        except KeyError:
            member = None
        if member is None:
            raise SystemExit("The WAL-G release archive has no binary.")
        staged = target.with_suffix(".partial")
        staged.write_bytes(member.read())
    if _sha256(staged) != BINARY_SHA256:
        staged.unlink()
        raise SystemExit("The WAL-G binary has an unexpected SHA-256.")
    staged.chmod(0o755)
    staged.replace(target)


def main() -> None:
    """Download the release archive and install its binary."""
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "wal-g.tar.gz"
        with urllib.request.urlopen(URL, timeout=120) as remote, archive.open("wb") as local:
            shutil.copyfileobj(remote, local)
        install(archive)


if __name__ == "__main__":
    main()
