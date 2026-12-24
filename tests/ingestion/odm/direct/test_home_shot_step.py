"""The home-shot step of direct-ODM processors: snapshot, mapped area, script, and order."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import home_shot_step, home_shots
from ingestion.odm.direct.batch_process_job import build_direct_odm_job
from ingestion.odm.direct.local_job import build_local_odm_job
from tests.support.k8s_manifest_support import pod_spec_of

BLOCK_P = "IHV/SORTED/BLOCKS/P/2026-07-24/m3m/DJI_202607241228_015"


def test_snapshot_holds_each_exported_boundary_near_home() -> None:
    """The snapshot equals the boundaries of the tracked export within 30 m of home."""
    export = json.loads(home_shot_step.BOUNDARY_EXPORT.read_text(encoding="utf-8"))
    snapshot = json.loads(home_shot_step.HOME_AREA_BOUNDARIES.read_text(encoding="utf-8"))
    assert snapshot == home_shot_step.home_area_boundaries(export), (
        "Refresh the snapshot: python3 -m ingestion.odm.direct.home_shot_step, then Prettier"
    )
    names = {item["boundary_name"] for item in snapshot["boundaries"]}
    assert {"I", "H2", "H4", "H5", "Big 2/Still boundary"} <= names


@pytest.mark.parametrize(
    ("prefix", "names"),
    [
        ("IHV/SORTED/BLOCKS/P+Q/2026-07-24/m3m/DJI_202607241228_015", ["P", "Q"]),
        ("IHV/SORTED/BLOCKS/B-North/2026-06-26/m3m/m3m-2026-06-26-b-north", ["B North"]),
        (
            "IHV/SORTED/UGCS/Big-2+Big-3/2026-08-04/m3m/DJI_202608041157_005",
            ["Big 2/Still boundary", "Big 3/Still boundary"],
        ),
        (
            "IHV/SORTED/UGCS/Big-2/2026-05-27/m3m/MISSIONS/mission-2026-05-27-big-2-1338-1416",
            ["Big 2/Still boundary"],
        ),
        ("IHV/SORTED/BLOCKS/H5/2025-08-27/m3m/DJI_202508271641_001", ["H5"]),
        ("IHV_UPLOAD/_unsorted/M3M/DJI_202606011407_003", []),
    ],
)
def test_mapped_area_comes_from_the_sorted_prefix(prefix: str, names: list[str]) -> None:
    """Blocks and routes of the sorted prefix name the mapped area; unsorted sets have none."""
    assert home_shot_step.mapped_area_names({"set_prefix": prefix}) == names


def test_payload_holds_only_mapped_polygons_near_home() -> None:
    """H5 lies next to H4, so its polygon goes along. P lies far from home, so it does not."""
    h5 = home_shot_step.home_shot_payload({"set_prefix": "IHV/SORTED/BLOCKS/H5/x/m3m/y"})
    assert sorted(h5["home_blocks"]) == ["H2", "H4", "I"]
    assert h5["mapped_area"]["names"] == ["H5"] and len(h5["mapped_area"]["polygons"]) == 1
    far = home_shot_step.home_shot_payload({"set_prefix": BLOCK_P})
    assert far["mapped_area"] == {"names": ["P"], "polygons": []}


def _flight_photos() -> list[dict[str, Any]]:
    """Return four-band photos of a launch shot inside I and a survey 440 m south of it."""
    snapshot = json.loads(home_shot_step.HOME_AREA_BOUNDARIES.read_text(encoding="utf-8"))
    polygons = {item["boundary_name"]: item["coordinates"] for item in snapshot["boundaries"]}
    ring = polygons["I"][0][0]
    lon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
    lat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
    assert home_shots.inside(lon, lat, polygons["I"])
    rows = [(lon, lat, 0.0, "20260724120000_0001")]
    for i in range(12):
        seconds = 60 + 2 * i
        stamp = f"2026072412{seconds // 60:02d}{seconds % 60:02d}_{i + 2:04d}"
        rows.append((lon + 0.0002 * i, lat - 0.004, 10.0, stamp))
    home = [polygons[name] for name in home_shots.HOME_BLOCKS]
    assert all(home_shots.distance_m(x, y, p) > 60 for x, y, _, _ in rows[1:] for p in home)
    return [
        {
            "filename": f"DJI_{stamp}_MS_{band}.TIF",
            "longitude": x,
            "latitude": y,
            "speed_x": speed,
            "speed_y": 0.0,
        }
        for x, y, speed, stamp in rows
        for band in ("G", "R", "RE", "NIR")
    ]


def _run(script: str) -> None:
    """Run a generated step with the interpreter of the tests as python3."""
    env = dict(
        os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    )
    subprocess.run(
        ["bash", "-c", script], check=True, env=env, capture_output=True, timeout=60
    )


def test_step_moves_home_shots_aside_and_an_attempt_restores_them(tmp_path: Path) -> None:
    """The exclusion leaves every band of the launch shot out, and the restore undoes it."""
    photos = _flight_photos()
    (tmp_path / "images").mkdir()
    for photo in photos:
        (tmp_path / "images" / photo["filename"]).write_bytes(photo["filename"].encode())
    original = json.dumps(photos).encode()
    (tmp_path / "images.json").write_bytes(original)
    entry = {"set_prefix": BLOCK_P}
    script = home_shot_step.restore_script(str(tmp_path)) + home_shot_step.exclusion_script(
        entry, str(tmp_path)
    )
    launch = {f"DJI_20260724120000_0001_MS_{band}.TIF" for band in ("G", "R", "RE", "NIR")}

    def check_left_out() -> None:
        held = tmp_path / home_shots.HELD_DIR
        assert {path.name for path in held.iterdir()} == launch
        assert not any((tmp_path / "images" / name).exists() for name in launch)
        kept = json.loads((tmp_path / "images.json").read_text())
        assert len(kept) == len(photos) - 4
        assert (tmp_path / home_shots.SAVED_CACHE_NAME).read_bytes() == original
        review = json.loads((tmp_path / home_shots.REVIEW_NAME).read_text())
        assert review["home_shot_count"] == 1 and review["excluded_image_count"] == 4
        assert review["home_shots"][0]["reasons"] == [
            "outside_mapped_area",
            "out_of_sequence",
            "below_survey_speed",
        ]

    _run(script)
    check_left_out()
    _run(home_shot_step.restore_script(str(tmp_path)))
    assert (tmp_path / "images.json").read_bytes() == original
    assert all((tmp_path / "images" / photo["filename"]).is_file() for photo in photos)
    assert not (tmp_path / home_shots.HELD_DIR).exists()
    assert not (tmp_path / home_shots.SAVED_CACHE_NAME).exists()
    _run(script)
    check_left_out()
    _run(script)
    check_left_out()


def test_step_refuses_a_missing_home_shot_image(tmp_path: Path) -> None:
    """A photo list that names an image absent from the workspace stops the processor."""
    photos = _flight_photos()
    (tmp_path / "images").mkdir()
    (tmp_path / "images.json").write_text(json.dumps(photos))
    with pytest.raises(subprocess.CalledProcessError):
        _run(home_shot_step.exclusion_script({"set_prefix": BLOCK_P}, str(tmp_path)))


@pytest.mark.parametrize("asset_class", ["drone_multispectral", "drone_rgb_image"])
def test_processor_leaves_home_shots_out_after_its_checks_and_before_odm(
    asset_class: str,
) -> None:
    """Restore, source checks, the exclusion, and then ODM, in that order."""
    entry = {
        "asset_class": asset_class,
        "dataset_id": "drone-multispectral-20250827-h5-dji-202508271641-001",
        "set_prefix": "IHV/SORTED/BLOCKS/H5/2025-08-27/m3m/DJI_202508271641_001",
    }
    script = pod_spec_of(build_direct_odm_job(entry, batch_id="home", require_metadata=True))[
        "containers"
    ][0]["args"][0]
    restore = script.index(home_shots.SAVED_CACHE_NAME)
    verify = script.index("ODM metadata cache changed after preflight")
    step = script.index("<<'PY_ODM_HOME_SHOTS'")
    odm = script.index("python3 run.py")
    assert restore < verify < step < odm
    assert script.count("<<'PY_ODM_HOME_SHOTS'") == 1
    assert '"names":["H5"]' in script
    assert len(script.encode()) < 100_000
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)
    plain = pod_spec_of(build_direct_odm_job(entry, batch_id="home"))["containers"][0]
    assert "PY_ODM_HOME_SHOTS" not in plain["args"][0]


def test_node_local_processor_runs_the_step() -> None:
    """The node-local processor container carries the same step."""
    entry = {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260724-p-dji-202607241228-015",
        "set_prefix": BLOCK_P,
        "workspace_mode": "node_local",
        "total_size": 1024**3,
    }
    pod = pod_spec_of(build_local_odm_job(entry, batch_id="home", require_metadata=True))
    process = next(c for c in pod["initContainers"] if c["name"] == "process")
    assert "PY_ODM_HOME_SHOTS" in process["args"][0]
