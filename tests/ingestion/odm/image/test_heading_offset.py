"""Tests for the heading offset of ``ingestion/odm/image/heading_offset.py``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.odm.image import heading_offset


class FakePhoto:
    """A stand-in for ODM_Photo whose OPK is a function of the yaw."""

    yaw: float
    omega: float
    phi: float
    kappa: float

    def compute_opk(self) -> None:
        """Set the kappa from the yaw, as compute_opk does for a nadir shot."""
        self.kappa = -self.yaw


class StuckPhoto(FakePhoto):
    """A stand-in whose compute_opk leaves the OPK unchanged."""

    def compute_opk(self) -> None:
        """Leave the OPK as it was."""


def _database(path: Path, yaws: list[float | None]) -> Path:
    """Write an images.json with one photo for each yaw."""
    records = [
        {"filename": f"p{i}.TIF", "yaw": yaw, "omega": 0.0, "phi": 0.0, "kappa": 0.0}
        for i, yaw in enumerate(yaws)
    ]
    file = path / "images.json"
    file.write_text(json.dumps(records))
    return file


def test_turned_wraps_to_the_half_circle() -> None:
    """A yaw of 179 degrees turned by 5 degrees becomes -176 degrees."""
    assert heading_offset.turned(179.0, 5.0) == pytest.approx(-176.0)
    assert heading_offset.turned(-10.0, -27.15) == pytest.approx(-37.15)


def test_each_photo_with_a_yaw_takes_the_offset_and_a_new_opk(tmp_path: Path) -> None:
    """Photos with a yaw turn and get a new OPK, and photos without one stay as they are."""
    file = _database(tmp_path, [10.0, None, -170.0])
    assert heading_offset.apply_offset(file, -22.75, FakePhoto) == 2
    records = json.loads(file.read_text())
    assert [r["yaw"] for r in records] == [
        pytest.approx(-12.75),
        None,
        pytest.approx(167.25),
    ]
    assert records[0]["kappa"] == pytest.approx(12.75)
    assert records[1]["kappa"] == 0.0


def test_the_tag_database_is_kept_and_a_second_run_stops(tmp_path: Path) -> None:
    """The first run keeps images.tags.json, so a second offset is refused."""
    file = _database(tmp_path, [10.0])
    original = file.read_text()
    heading_offset.apply_offset(file, -1.5, FakePhoto)
    assert (tmp_path / "images.tags.json").read_text() == original
    with pytest.raises(SystemExit, match="applied before"):
        heading_offset.apply_offset(file, -1.5, FakePhoto)


def test_a_photo_without_a_new_opk_stops_the_offset(tmp_path: Path) -> None:
    """A compute_opk that leaves the OPK unchanged stops the script."""
    file = _database(tmp_path, [10.0])
    with pytest.raises(SystemExit, match="gave no new OPK"):
        heading_offset.apply_offset(file, -1.5, StuckPhoto)


def test_the_command_needs_two_arguments() -> None:
    """The command refuses a call without the database and the offset."""
    with pytest.raises(SystemExit, match="usage"):
        heading_offset.main(["images.json"])
