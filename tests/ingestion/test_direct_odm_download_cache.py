"""Check selected cache recovery before any source-copy retry."""

from pathlib import Path
import pytest
from ingestion.odm.direct_odm_download_cache import normalize_cache


def put(root: Path, name: str, content: bytes = b"abc") -> Path:
    """Write one controlled cache file."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_cache_recovery_preserves_file_identity_and_retains_fragments(tmp_path: Path) -> None:
    """Recovery renames cache files into their member folders and retains fragments once."""
    work = tmp_path / "work"
    path = put(work, "images/one.TIF")
    before = path.stat()
    put(work, "member-1/images/two.TIF", b"second")
    put(work, "member-1/images/two.TIF.dead.partial", b"fragment")
    retained = tmp_path / "retained"
    result = normalize_cache(work, {"one.TIF": 0, "two.TIF": 1}, retained)
    moved = work / "member-0/images/one.TIF"
    assert (moved.stat().st_ino, moved.stat().st_mtime_ns) == (
        before.st_ino,
        before.st_mtime_ns,
    )
    assert moved.read_bytes() == b"abc"
    assert (
        retained / "fragments/member-1/images/two.TIF.dead.partial"
    ).read_bytes() == b"fragment"
    assert result == {"restored": 1, "fragment": 1, "duplicate": 0, "bytes_preserved": 11}
    assert (
        normalize_cache(work, {"one.TIF": 0, "two.TIF": 1}, retained)["bytes_preserved"] == 0
    )


def test_conflicting_cache_copies_fail_before_the_first_move(tmp_path: Path) -> None:
    """Differing copies of one cache file stop recovery before any file moves."""
    work = tmp_path / "work"
    original = put(work, "images/one.TIF")
    put(work, "images/two.TIF", b"right")
    put(work, "member-1/images/two.TIF", b"wrong")
    with pytest.raises(ValueError, match="copies differ"):
        normalize_cache(work, {"one.TIF": 0, "two.TIF": 1}, tmp_path / "retained")
    assert original.read_bytes() == b"abc"
    assert not (work / "member-0").exists()


def test_identical_copies_are_retained_outside_the_product(tmp_path: Path) -> None:
    """An identical extra copy moves to the retained duplicates folder."""
    work = tmp_path / "work"
    put(work, "images/one.TIF")
    put(work, "member-0/images/one.TIF")
    retained = tmp_path / "retained"
    result = normalize_cache(work, {"one.TIF": 0}, retained)
    assert result["duplicate"] == 1
    assert (retained / "duplicates/one.TIF").read_bytes() == b"abc"


@pytest.mark.parametrize("case", ["unknown", "symlink", "wrong_member", "retained_fragment"])
def test_invalid_cache_layout_does_not_move_valid_files(tmp_path: Path, case: str) -> None:
    """An invalid cache layout stops recovery before any valid file moves."""
    work = tmp_path / "work"
    original = put(work, "images/one.TIF")
    retained = tmp_path / "retained"
    if case == "unknown":
        put(work, "images/unknown.TIF")
    elif case == "symlink":
        put(work, "member-1/images/target.TIF").unlink()
        (work / "member-1/images/two.TIF").symlink_to(original)
    elif case == "wrong_member":
        put(work, "member-0/images/two.TIF")
    else:
        put(work, "member-1/images/two.TIF.dead.partial", b"new")
        put(retained, "fragments/member-1/images/two.TIF.dead.partial", b"retained")
    with pytest.raises(ValueError):
        normalize_cache(work, {"one.TIF": 0, "two.TIF": 1}, retained)
    assert original.read_bytes() == b"abc"
    assert not (work / "member-0/images/one.TIF").exists()


@pytest.mark.parametrize(
    "case", ["fragment_parent", "duplicate_parent", "dangling", "not_directory"]
)
def test_retention_destinations_are_validated_before_any_move(
    tmp_path: Path, case: str
) -> None:
    """A bad retention path cannot move valid cache files or change another product."""
    work = tmp_path / "work"
    original = put(work, "images/one.TIF")
    identity = (original.stat().st_ino, original.stat().st_mtime_ns)
    outside = tmp_path / "other-product"
    sentinel = put(outside, "sentinel.TIF", b"untouched")
    retained = tmp_path / "retained"
    retained.mkdir()
    if case == "duplicate_parent":
        put(work, "images/two.TIF")
        put(work, "member-1/images/two.TIF")
        (retained / "duplicates").symlink_to(outside, target_is_directory=True)
    else:
        fragment = "member-1/images/two.TIF.dead.partial"
        put(work, fragment, b"fragment")
        if case == "fragment_parent":
            (retained / "fragments").symlink_to(outside, target_is_directory=True)
        elif case == "not_directory":
            put(retained, "fragments", b"existing file")
        else:
            target = retained / "fragments" / fragment
            target.parent.mkdir(parents=True)
            target.symlink_to(outside / "absent")
    with pytest.raises(ValueError):
        normalize_cache(work, {"one.TIF": 0, "two.TIF": 1}, retained)
    assert (original.stat().st_ino, original.stat().st_mtime_ns) == identity
    assert {p.relative_to(outside).as_posix() for p in outside.rglob("*")} == {"sentinel.TIF"}
    assert sentinel.read_bytes() == b"untouched"
