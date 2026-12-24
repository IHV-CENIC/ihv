"""Review synthetic orthophotos for in-block holes and geometric disagreement."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from ingestion.odm.direct import orthophoto_quality_review as review
from ingestion.odm.direct.orthophoto_quality_catalog import CatalogMap
from tests.support.orthophoto_raster_support import (
    block_outline,
    rotated,
    rows,
    texture,
    write_orthophoto,
    write_overview_only_map,
)

SHAPE = (640, 640)


def _ground(bearing_deg: float = 20.0) -> np.ndarray:
    """Return 64 m of ground texture at 0.1 m with rows every 2.5 m along a bearing."""

    return 0.5 * texture(SHAPE) + rows(SHAPE, 25, bearing_deg)


def _references(
    maps: dict[str, Path | None],
    asked: list[list[str]] | None = None,
    passed_over: Sequence[Mapping[str, str]] = (),
) -> review.ReferenceLookup:
    """Return a lookup that gives each named block its map, and records the names it gets.

    A block named with None has candidates but no qualified map.
    """

    def lookup(names: Sequence[str]) -> dict[str, dict[str, object]]:
        """Return the reference of each asked block that has a candidate."""

        if asked is not None:
            asked.append(list(names))
        return {
            name: {
                "map": (
                    None
                    if maps[name] is None
                    else CatalogMap(
                        f"ref-{name}", str(maps[name]), "2026-06-01", "multispectral"
                    )
                ),
                "qualified_by": None if maps[name] is None else "quality_review",
                "passed_over": list(passed_over),
            }
            for name in names
            if name in maps
        }

    return lookup


def test_a_hole_inside_a_block_flags_and_a_hole_outside_is_reported_apart(
    tmp_path: Path,
) -> None:
    """Only the hole inside a vineyard block flags. An edge gap is no hole at all."""

    valid = np.ones(SHAPE, dtype=bool)
    valid[100:140, 100:140] = False
    valid[300:360, 400:460] = False
    valid[:, :20] = False
    path = write_orthophoto(tmp_path / "map.tif", _ground(), valid)
    outlines = [block_outline("West", 0, 0, 32, 64), block_outline("Far", 200, 200, 260, 260)]

    result = review.review_orthophoto(str(path), outlines)

    assert list(result["blocks"]) == ["West"]
    assert result["blocks"]["West"]["holes"] == {"count": 1, "m2": 16.0, "largest_m2": 16.0}
    assert result["blocks"]["West"]["geometry"] == {"status": "no_reference"}
    assert result["outside_blocks"] == {"holes": {"count": 1, "m2": 36.0, "largest_m2": 36.0}}
    assert result["flags"] == [{"block": "West", "kind": "hole", "largest_m2": 16.0}]
    assert result["status"] == "flagged"
    assert (result["band"], result["res_m"], result["crs"]) == ("nir", 0.1, "EPSG:32610")


def test_a_large_hole_outside_every_block_never_flags(tmp_path: Path) -> None:
    """Areas outside the blocks were never meant to be captured, so their holes only count."""

    valid = np.ones(SHAPE, dtype=bool)
    valid[300:400, 400:500] = False
    path = write_orthophoto(tmp_path / "map.tif", _ground(), valid)

    result = review.review_orthophoto(str(path), [block_outline("West", 0, 0, 32, 64)])

    assert result["blocks"]["West"]["holes"]["count"] == 0
    assert result["outside_blocks"]["holes"]["largest_m2"] == 100.0
    assert result["flags"] == []
    assert result["status"] == "clean"


def test_rows_turned_in_place_against_the_reference_do_not_flag(tmp_path: Path) -> None:
    """A 15° change of row direction on unchanged ground keeps the block clean."""

    valid = np.ones(SHAPE, dtype=bool)
    ground = 0.5 * texture(SHAPE)
    reference = write_orthophoto(tmp_path / "before.tif", ground + rows(SHAPE, 25, 20), valid)
    candidate = write_orthophoto(tmp_path / "after.tif", ground + rows(SHAPE, 25, 35), valid)
    outlines = [block_outline("All", -1, -1, 65, 65)]

    before = review.review_orthophoto(str(reference), outlines)
    result = review.review_orthophoto(
        str(candidate), outlines, references=_references({"All": reference})
    )

    block = result["blocks"]["All"]
    turn = block["rows"]["mean"] - before["blocks"]["All"]["rows"]["mean"]
    assert turn == pytest.approx(15.0, abs=2.0)
    assert block["geometry"]["status"] == "measured"
    assert block["geometry"]["windows"] == 9
    assert abs(block["geometry"]["rotation_deg"]) < 0.1
    assert block["geometry"]["misfit_m"] < 0.1
    assert block["geometry"]["flagged"] is False
    assert result["status"] == "clean"
    assert result["policy"]["row_direction"] == "diagnostic"


def test_a_map_turned_two_degrees_against_its_reference_flags_its_block(
    tmp_path: Path,
) -> None:
    """The self-test turn of 2° reads as about 2° and flags the block geometry."""

    ground = _ground()
    turned, covered = rotated(ground, 2.0)
    reference = write_orthophoto(tmp_path / "before.tif", ground, np.ones(SHAPE, dtype=bool))
    candidate = write_orthophoto(tmp_path / "after.tif", turned, covered)

    result = review.review_orthophoto(
        str(candidate),
        [block_outline("All", -1, -1, 65, 65)],
        references=_references({"All": reference}),
    )

    [flag] = result["flags"]
    assert flag["block"] == "All"
    assert flag["kind"] == "geometry"
    assert flag["rotation_deg"] == pytest.approx(2.0, abs=0.15)
    assert result["status"] == "flagged"


def test_each_captured_block_records_its_own_reference_or_none(tmp_path: Path) -> None:
    """The lookup gets only the captured blocks. Each block records the map it was fit to,
    the review that qualified that map, and each closer map that it passed over.
    """

    ground = _ground()
    valid = np.ones(SHAPE, dtype=bool)
    reference = write_orthophoto(tmp_path / "before.tif", ground, valid)
    candidate = write_orthophoto(tmp_path / "after.tif", ground, valid)
    outlines = [
        block_outline("West", 0, 0, 32, 64),
        block_outline("East", 32, 0, 64, 64),
        block_outline("Far", 200, 200, 260, 260),
    ]
    asked: list[list[str]] = []
    passed_over = [{"dataset_id": "ref-early", "reason": "unreviewed"}]

    result = review.review_orthophoto(
        str(candidate),
        outlines,
        references=_references({"West": reference, "East": None}, asked, passed_over),
    )

    assert asked == [["East", "West"]]
    west = result["blocks"]["West"]["geometry"]
    assert west["status"] == "measured"
    assert west["reference"] == {
        "dataset_id": "ref-West",
        "orthophoto": str(reference),
        "capture_date": "2026-06-01",
        "modality": "multispectral",
    }
    assert west["qualified_by"] == "quality_review"
    assert west["passed_over"] == passed_over
    assert abs(west["rotation_deg"]) < 0.1
    assert result["blocks"]["East"]["geometry"] == {
        "status": "no_reference",
        "passed_over": passed_over,
    }
    assert result["status"] == "clean"


_MEASURE = """
import json, resource, sys
from ingestion.odm.direct import orthophoto_quality_review as review
from tests.support.orthophoto_raster_support import block_outline
result = review.review_orthophoto(sys.argv[1], [block_outline("Cd", 0, 0, 168, 168)])
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
peak_bytes = peak if sys.platform == "darwin" else peak * 1024
print(json.dumps({"result": result, "peak_bytes": peak_bytes}))
"""


def test_a_4_5_gpx_cog_is_read_at_0_1_m_from_its_overviews_inside_2_gib(
    tmp_path: Path,
) -> None:
    """Memory follows the ground area. A 4.5 Gpx map at 2.5 mm covers 2.8 ha.

    The map claims 67,200 pixels a side at 2.5 mm, and keeps its pixels in one 8 cm overview,
    as a COG does. A read of the full level would need 18 GB of float32. The review runs in a
    child process, so its peak resident memory is its own.
    """

    side = 2100
    valid = np.ones((side, side), dtype=bool)
    valid[500:600, 500:600] = False
    ground = 0.5 * texture((side, side)) + rows((side, side), 31, 20)
    path = write_overview_only_map(tmp_path, ground, valid, native_m=0.0025, factor=32)
    root = Path(__file__).resolve().parents[4]

    measured = subprocess.run(
        [sys.executable, "-c", _MEASURE, str(path)],
        capture_output=True,
        check=True,
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root)},
        text=True,
        timeout=120,
    )

    report = json.loads(measured.stdout)
    result = report["result"]
    assert (67_200**2) > 4.5e9
    assert (result["res_m"], result["size_m"]) == (0.1, [168.0, 168.0])
    assert result["blocks"]["Cd"]["holes"] == {"count": 1, "m2": 64.0, "largest_m2": 64.0}
    assert report["peak_bytes"] < 2 * 1024**3


def test_command_writes_the_result_and_records_a_failed_read(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    """The command writes the review, and on a read error writes the error and exits 1.

    With the dataset, date, and modality it looks up the references. ``--reference`` names
    one map for every block instead.
    """

    path = write_orthophoto(tmp_path / "map.tif", _ground(), np.ones(SHAPE, dtype=bool))
    outline = block_outline("All", -1, -1, 65, 65)
    blocks = tmp_path / "blocks.geojson"
    blocks.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "boundary_name": "All",
                            "boundary_type": "vineyard_block",
                        },
                        "geometry": outline.geometry,
                    },
                    {
                        "type": "Feature",
                        "properties": {
                            "boundary_name": "Route",
                            "boundary_type": "ugcs_route_boundary",
                        },
                        "geometry": outline.geometry,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    output, failed = tmp_path / "out" / "review.json", tmp_path / "failed.json"
    shared = ["--blocks-geojson", str(blocks)]
    missing = str(tmp_path / "missing.tif")

    looked_up: list[tuple[list[str], CatalogMap]] = []
    monkeypatch.setattr(
        review,
        "find_references",
        lambda names, reviewed: looked_up.append((list(names), reviewed)) or {},
    )
    lookup = ["--dataset-id", "d", "--capture-date", "2026-07-17", "--modality", "rgb"]
    given = tmp_path / "given.json"

    assert review.main(["--orthophoto", str(path), "--output", str(output), *shared]) == 0
    assert review.main(["--orthophoto", missing, "--output", str(failed), *shared]) == 1
    assert (
        review.main(["--orthophoto", str(path), "--output", str(output), *shared, *lookup])
        == 0
    )
    assert (
        review.main(
            [
                "--orthophoto",
                str(path),
                "--output",
                str(given),
                *shared,
                "--reference",
                str(path),
            ]
        )
        == 0
    )

    written = json.loads(output.read_text(encoding="utf-8"))
    assert list(written["blocks"]) == ["All"]
    assert written["status"] == "clean"
    error = json.loads(failed.read_text(encoding="utf-8"))
    assert error["status"] == "error"
    assert error["error"].startswith("RasterioIOError")
    first, second, *_ = capsys.readouterr().out.splitlines()
    assert json.loads(first) == {"flags": [], "output": str(output), "status": "clean"}
    assert json.loads(second)["status"] == "error"
    assert looked_up == [(["All"], CatalogMap("d", str(path), "2026-07-17", "rgb"))]
    fitted = json.loads(given.read_text(encoding="utf-8"))["blocks"]["All"]["geometry"]
    assert fitted["reference"]["orthophoto"] == str(path)
    assert fitted["rotation_deg"] == 0.0


def test_block_outlines_keep_only_vineyard_blocks() -> None:
    """Route boundaries never count as blocks, and a source without blocks fails."""

    records = [
        {
            "boundary_name": "H4",
            "boundary_type": "vineyard_block",
            "geometry": {"type": "Point"},
        },
        {"boundary_name": "H4", "boundary_type": "ugcs_route_boundary", "geometry": {}},
    ]

    assert review.block_outlines_from_records(records) == [
        review.BlockOutline("H4", {"type": "Point"})
    ]
    with pytest.raises(ValueError, match="no vineyard block outlines"):
        review.block_outlines_from_records(records[1:])


def test_s3_sources_read_through_the_path_style_endpoint() -> None:
    """An S3 URI opens through /vsis3/ on the endpoint that S3_ENDPOINT_URL names."""

    options = review.gdal_options({"S3_ENDPOINT_URL": "https://s3.example.test/"})

    assert review.gdal_source("s3://bucket/a/b.tif") == "/vsis3/bucket/a/b.tif"
    assert review.gdal_source("https://host/b.tif") == "https://host/b.tif"
    assert review.gdal_source("/west/run/b.tif") == "/west/run/b.tif"
    assert options["AWS_S3_ENDPOINT"] == "s3.example.test"
    assert (options["AWS_HTTPS"], options["AWS_VIRTUAL_HOSTING"]) == ("YES", "FALSE")
    assert "AWS_S3_ENDPOINT" not in review.gdal_options({})
