"""Regression tests for shared KMZ archive and ElementTree rewrite ownership."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from gis.kmz.kmz_io import rewrite_kmz_doc, rewrite_kmz_tree


def test_rewrite_kmz_tree_owns_xml_lifecycle_and_archive_filtering(
    tmp_path: Path,
) -> None:
    """Apply payload transforms around one tree mutation while preserving archive metadata."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "nested" / "output.kmz"
    with zipfile.ZipFile(input_path, "w") as archive:
        archive.comment = b"IHV archive"
        archive.writestr("doc.kml", b"<BROKEN><name>before</name></BROKEN>")
        archive.writestr("files/keep.txt", b"keep")
        archive.writestr("files/drop.txt", b"drop")

    lifecycle: list[str] = []

    def prepare_payload(payload: bytes) -> bytes:
        lifecycle.append("input")
        return payload.replace(b"BROKEN", b"root")

    def update_tree(root: ET.Element) -> dict[str, int]:
        lifecycle.append("mutate")
        name = root.find("name")
        assert name is not None
        name.text = "after"
        return {"updated": 1}

    def finalize_payload(payload: bytes) -> bytes:
        lifecycle.append("output")
        return payload.replace(b"after", b"final")

    result = rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
        input_transform=prepare_payload,
        output_transform=finalize_payload,
        copy_entry=lambda info: info.filename == "files/keep.txt",
    )

    assert result == {"updated": 1}
    assert lifecycle == ["input", "mutate", "output"]
    with zipfile.ZipFile(output_path) as archive:
        assert archive.comment == b"IHV archive"
        assert archive.namelist() == ["doc.kml", "files/keep.txt"]
        assert archive.read("files/keep.txt") == b"keep"
        root = ET.fromstring(archive.read("doc.kml"))
    assert root.findtext("name") == "final"


def _write_archive(path: Path, *, entries: dict[str, bytes], comment: bytes = b"") -> None:
    """Write one KMZ archive with the given entries and comment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.comment = comment
        for name, payload in entries.items():
            archive.writestr(name, payload)


def test_rewrite_kmz_doc_rejects_an_archive_without_a_document(tmp_path: Path) -> None:
    """Name the offending archive when it holds no doc.kml entry."""
    input_path = tmp_path / "no-doc.kmz"
    _write_archive(input_path, entries={"files/only.txt": b"only"})

    with pytest.raises(ValueError, match="does not contain doc.kml"):
        rewrite_kmz_doc(
            input_path=input_path,
            output_path=tmp_path / "out.kmz",
            updater=lambda payload: (payload, None),
        )

    assert not (tmp_path / "out.kmz").exists()


def test_rewrite_kmz_doc_replaces_the_source_archive_in_place(tmp_path: Path) -> None:
    """Rewrite one archive onto its own path while keeping every other entry."""
    archive_path = tmp_path / "in-place.kmz"
    _write_archive(
        archive_path,
        entries={"doc.kml": b"<root>before</root>", "files/keep.bin": b"keep"},
        comment=b"IHV archive",
    )

    result = rewrite_kmz_doc(
        input_path=archive_path,
        output_path=archive_path,
        updater=lambda payload: (payload.replace(b"before", b"after"), len(payload)),
    )

    assert result == len(b"<root>before</root>")
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.comment == b"IHV archive"
        assert archive.namelist() == ["doc.kml", "files/keep.bin"]
        assert archive.read("doc.kml") == b"<root>after</root>"
        assert archive.read("files/keep.bin") == b"keep"


def test_rewrite_kmz_doc_keeps_every_entry_without_a_predicate(tmp_path: Path) -> None:
    """Copy all non-document entries when no copy_entry predicate is given."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "out" / "output.kmz"
    _write_archive(
        input_path,
        entries={"doc.kml": b"<root/>", "a.txt": b"a", "b.txt": b"b"},
    )

    rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=lambda payload: (payload, None),
    )

    with zipfile.ZipFile(output_path) as archive:
        assert archive.namelist() == ["doc.kml", "a.txt", "b.txt"]


def test_rewrite_kmz_doc_leaves_no_staged_file_when_the_write_fails(tmp_path: Path) -> None:
    """Remove the staged archive and write no output when copying an entry fails."""
    input_path = tmp_path / "input.kmz"
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    _write_archive(input_path, entries={"doc.kml": b"<root/>", "files/keep.txt": b"keep"})

    def refuse(_info: zipfile.ZipInfo) -> bool:
        raise OSError("archive entry unavailable")

    with pytest.raises(OSError, match="archive entry unavailable"):
        rewrite_kmz_doc(
            input_path=input_path,
            output_path=output_dir / "output.kmz",
            updater=lambda payload: (payload, None),
            copy_entry=refuse,
        )

    assert list(output_dir.iterdir()) == []
    with zipfile.ZipFile(input_path) as archive:
        assert archive.namelist() == ["doc.kml", "files/keep.txt"]
