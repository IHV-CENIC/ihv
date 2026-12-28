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


def _check(*flights: tuple[str, str, float]) -> dict[str, object]:
    """Return a heading check record with a flight for each first and last name and offset."""
    return {
        "offset": 0.0,
        "flights": [
            {"flight": n, "first": first, "last": last, "offset": offset}
            for n, (first, last, offset) in enumerate(flights, start=1)
        ],
    }


def _photos(path: Path, names: list[str], yaw: float | None = 10.0) -> Path:
    """Write an images.json with one photo of each name, each at one yaw."""
    records = [
        {"filename": name, "yaw": yaw, "omega": 0.0, "phi": 0.0, "kappa": 0.0}
        for name in names
    ]
    file = path / "images.json"
    file.write_text(json.dumps(records))
    return file


def test_each_photo_takes_the_offset_of_its_flight(tmp_path: Path) -> None:
    """Photos take the offset of the flight that holds their capture time, or the nearest one.

    A photo 5 minutes before the second flight and 15 minutes after the first is nearer the
    second. Each band of a capture takes the same offset.
    """
    check = _check(
        ("DJI_20251217120000_0001_MS_G.TIF", "DJI_20251217122000_0400_MS_G.TIF", -0.67),
        ("DJI_20251217124000_0001_MS_G.TIF", "DJI_20251217130000_0400_MS_G.TIF", -2.63),
    )
    names = [
        "DJI_20251217115500_0001_MS_NIR.TIF",
        "DJI_20251217121000_0200_MS_G.TIF",
        "DJI_20251217121000_0200_MS_RE.TIF",
        "DJI_20251217123500_0001_MS_G.TIF",
        "DJI_20251217125000_0200_MS_R.TIF",
    ]
    file = _photos(tmp_path, names)
    assert heading_offset.apply_offset(file, check, FakePhoto) == 5
    yaws = [record["yaw"] for record in json.loads(file.read_text())]
    assert yaws == pytest.approx([9.33, 9.33, 9.33, 7.37, 7.37])


def test_a_check_of_one_flight_turns_every_photo_by_its_offset(tmp_path: Path) -> None:
    """One flight needs no capture time: each photo takes its offset, as a number would."""
    check = _check(("IMG_0001_MS_G.TIF", "IMG_0040_MS_G.TIF", -1.5))
    file = _photos(tmp_path, ["IMG_0001_MS_G.TIF", "IMG_0099_MS_NIR.TIF"])
    assert heading_offset.apply_offset(file, check, FakePhoto) == 2
    assert [r["yaw"] for r in json.loads(file.read_text())] == pytest.approx([8.5, 8.5])


@pytest.mark.parametrize(
    ("check", "message"),
    [
        (_check(), "no flights"),
        (
            _check(
                (
                    "DJI_20251217120000_0001_MS_G.TIF",
                    "DJI_20251217122000_0400_MS_G.TIF",
                    -0.67,
                ),
                (
                    "DJI_20251217124000_0001_MS_G.TIF",
                    "DJI_20251217130000_0400_MS_G.TIF",
                    -2.63,
                ),
            ),
            "no capture time",
        ),
    ],
)
def test_a_check_that_cannot_place_a_photo_stops_the_offset(
    tmp_path: Path, check: dict[str, object], message: str
) -> None:
    """A record without flights, or a photo without a time among several flights, stops it."""
    file = _photos(tmp_path, ["IMG_0001_MS_G.TIF"])
    with pytest.raises(SystemExit, match=message):
        heading_offset.apply_offset(file, check, FakePhoto)


def test_the_command_takes_degrees_or_the_path_of_a_check_record(tmp_path: Path) -> None:
    """A number is an offset in degrees, and other text is the path of a check record."""
    record = tmp_path / "odm_heading_check.json"
    record.write_text(json.dumps(_check(("a", "b", -1.0))))
    assert heading_offset.offset_argument("-2.25") == -2.25
    assert heading_offset.offset_argument(str(record))["flights"][0]["offset"] == -1.0
