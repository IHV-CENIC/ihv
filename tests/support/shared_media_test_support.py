"""Share the source tree, the copy defaults, and the rclone check of the shared-media tests."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

import pytest

from storage.recovery.mirror import shared_media_writer as writer


SOURCE_FILES = {
    "IHV/SORTED/image.dat": b"image original",
    "IHV_UPLOAD/# retained.txt": b"hash name",
    "IHV_UPLOAD/; retained.txt": b"semicolon name",
    "IHV_UPLOAD/ leading and trailing ": b"spaces",
    "IHV_UPLOAD/zero": b"",
}


@pytest.fixture(autouse=True)
def real_rclone() -> None:
    """Fail each native file-copy test at once when rclone is not installed."""

    assert shutil.which("rclone"), "The native file-copy tests require rclone."


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Write a source tree with an empty folder, an empty file, and names that need care."""

    root = tmp_path / "source"
    (root / "IHV/SORTED/empty").mkdir(parents=True)
    (root / "IHV_UPLOAD").mkdir()
    for name, content in SOURCE_FILES.items():
        (root / name).write_bytes(content)
    return root


def copy(source: Path, destination: Path, **options: Any) -> dict[str, Any]:
    """Run one copy with no source floor, no free-space reserve, and no bandwidth limit."""

    return writer.copy_media(
        source,
        destination,
        minimum_files=1,
        minimum_bytes=1,
        reserve_bytes=0,
        bwlimit="off",
        **options,
    )
