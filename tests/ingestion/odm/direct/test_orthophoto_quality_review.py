"""Review synthetic orthophotos for in-block holes and geometric disagreement."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from ingestion.odm.direct import orthophoto_quality_review as review
from tests.support.orthophoto_raster_support import (
    block_outline,
    rotated,
    rows,
    texture,
    write_orthophoto,
)

SHAPE = (640, 640)


def _ground(bearing_deg: float = 20.0) -> np.ndarray:
    """Return 64 m of ground texture at 0.1 m with rows every 2.5 m along a bearing."""

    return 0.5 * texture(SHAPE) + rows(SHAPE, 25, bearing_deg)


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
    result = review.review_orthophoto(str(candidate), outlines, reference=str(reference))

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
        str(candidate), [block_outline("All", -1, -1, 65, 65)], reference=str(reference)
    )

    [flag] = result["flags"]
    assert flag["block"] == "All"
    assert flag["kind"] == "geometry"
    assert flag["rotation_deg"] == pytest.approx(2.0, abs=0.15)
    assert result["status"] == "flagged"


def test_command_writes_the_result_and_records_a_failed_read(tmp_path: Path, capsys) -> None:
    """The command writes the review, and on a read error writes the error and exits 1."""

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

    assert review.main(["--orthophoto", str(path), "--output", str(output), *shared]) == 0
    assert review.main(["--orthophoto", missing, "--output", str(failed), *shared]) == 1

    written = json.loads(output.read_text(encoding="utf-8"))
    assert list(written["blocks"]) == ["All"]
    assert written["status"] == "clean"
    error = json.loads(failed.read_text(encoding="utf-8"))
    assert error["status"] == "error"
    assert error["error"].startswith("RasterioIOError")
    first, second = capsys.readouterr().out.splitlines()
    assert json.loads(first) == {"flags": [], "output": str(output), "status": "clean"}
    assert json.loads(second)["status"] == "error"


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
