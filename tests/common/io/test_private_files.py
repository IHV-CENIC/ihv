"""Keep credential files owner-only from their first byte and whole on every replace."""

from __future__ import annotations

import os
from pathlib import Path
import stat

import pytest

from common.io.private_files import require_owner_only, write_private_text


def test_a_new_file_is_owner_only_under_an_open_umask(tmp_path: Path) -> None:
    """Create mode 0600 even when the umask would let every user read a new file."""

    path = tmp_path / "folder" / "secret.env"
    previous = os.umask(0)
    try:
        write_private_text(path, "TOKEN=value\n")
    finally:
        os.umask(previous)

    assert path.read_text() == "TOKEN=value\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_replace_restricts_an_open_file_and_leaves_no_temporary(tmp_path: Path) -> None:
    """Replace the content and the mode of an existing file in one rename."""

    path = tmp_path / "secret.env"
    path.write_text("old\n")
    path.chmod(0o644)

    write_private_text(path, "new\n")

    assert path.read_text() == "new\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert sorted(item.name for item in tmp_path.iterdir()) == ["secret.env"]


def test_a_failed_write_keeps_the_old_file(tmp_path: Path) -> None:
    """Leave the old credentials in place, with no temporary file, when the write fails."""

    path = tmp_path / "secret.env"
    path.write_text("old\n")

    with pytest.raises(UnicodeEncodeError):
        write_private_text(path, "TOKEN=\udc80\n")

    assert path.read_text() == "old\n"
    assert sorted(item.name for item in tmp_path.iterdir()) == ["secret.env"]


def test_require_owner_only_refuses_a_group_readable_file(tmp_path: Path) -> None:
    """Name the file when its group or other users can open it."""

    path = tmp_path / "secret.env"
    path.write_text("TOKEN=value\n")
    path.chmod(0o600)
    require_owner_only(path, "archive environment")
    path.chmod(0o640)

    with pytest.raises(PermissionError, match="archive environment is not owner-only"):
        require_owner_only(path, "archive environment")
