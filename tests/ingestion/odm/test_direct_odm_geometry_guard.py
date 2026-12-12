"""Check the pre-mesh geometry stop against measured ODM extents."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ingestion.odm.direct_odm_batch_process_job import build_direct_odm_job
from ingestion.odm.direct_odm_geometry_guard import (
    GeometryGuardError,
    check_geometry,
    guard_project,
)
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize(
    ("gps_span", "altitude_span", "cloud_span"),
    [
        ((802, 900), 61, (706, 1011, 69)),
        ((742, 1396), 104, (845, 1506, 123)),
        ((1379, 944), 110, (1496, 1093, 250)),
        ((753, 1392), 59, (854, 1489, 107)),
    ],
)
def test_completed_nadir_extents_pass_conservative_guard(
    gps_span: tuple[int, int], altitude_span: int, cloud_span: tuple[int, int, int]
) -> None:
    """The four measured June sets stay below the proposed hard limits."""

    check_geometry(gps_span, altitude_span, cloud_span)


def test_march25_runaway_extent_stops_before_meshing() -> None:
    """The observed cloud extent must fail against the capture's camera span."""

    with pytest.raises(GeometryGuardError, match="horizontal cloud span"):
        check_geometry((116, 316), 18, (964_000, 668_000, 665))


def test_large_vertical_outlier_stops_even_after_horizontal_crop() -> None:
    """A bounded horizontal footprint cannot hide the saved height outlier."""

    with pytest.raises(GeometryGuardError, match="vertical cloud span"):
        check_geometry((116, 316), 18, (288, 416, 665))


def test_versioned_nadir_processor_checks_filtered_cloud_before_mesh() -> None:
    """The live admission path must pause ODM at filterpoints and resume after the guard."""

    entry = {
        "dataset_id": "drone-rgb-image-20260325-example",
        "asset_class": "drone_rgb_image",
        "set_prefix": "IHV/SORTED/MISSIONS/2026-03-25/m3m/DJI_202603251213_005",
    }
    job = build_direct_odm_job(entry, batch_id="geometry-guard", require_metadata=True)
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert script.count("python3 run.py ") == 2
    assert "--end-with odm_filterpoints" in script
    assert "--rerun-from odm_meshing" in script
    assert "odm_geometry_guard.json" in script
    assert "benchmark-before-geometry-guard.txt" in script
    assert script.index("--end-with odm_filterpoints") < script.index(
        "--rerun-from odm_meshing"
    )
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


@pytest.mark.parametrize(
    ("cloud_span", "expected_status", "exit_code"),
    [((170, 220, 70), "passed", 0), ((20_000, 220, 70), "blocked", 1)],
)
def test_runtime_guard_records_pdal_decision(
    tmp_path: Path,
    cloud_span: tuple[int, int, int],
    expected_status: str,
    exit_code: int,
) -> None:
    """The embedded runtime entrypoint reads a filtered cloud and records the result."""

    project = tmp_path / "project"
    (project / "odm_filterpoints").mkdir(parents=True)
    (project / "odm_filterpoints" / "point_cloud.ply").write_bytes(b"ply\n")
    (project / "images.json").write_text(
        json.dumps(
            [
                {"latitude": 38.0, "longitude": -122.0, "altitude": 100.0},
                {"latitude": 38.001, "longitude": -121.999, "altitude": 101.0},
                {"latitude": 38.002, "longitude": -121.998, "altitude": 102.0},
            ]
        ),
        encoding="utf-8",
    )
    summary = tmp_path / "summary.json"
    summary.write_text(
        json.dumps(
            {
                "summary": {
                    "bounds": {
                        "minx": 0,
                        "miny": 0,
                        "minz": 0,
                        "maxx": cloud_span[0],
                        "maxy": cloud_span[1],
                        "maxz": cloud_span[2],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pdal = bin_dir / "pdal"
    write_executable(
        pdal,
        '#!/bin/sh\ntest "$1" = info && test "$2" = --summary || exit 2\n'
        'cat "$GUARD_TEST_SUMMARY"\n',
    )
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    env["GUARD_TEST_SUMMARY"] = str(summary)
    module = Path(sys.modules[guard_project.__module__].__file__ or "")
    result = subprocess.run(
        [sys.executable, str(module), str(project)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == exit_code
    evidence = json.loads((project / "odm_geometry_guard.json").read_text())
    assert evidence["status"] == expected_status
    assert evidence["source_image_count"] == 3
    assert evidence["filtered_cloud_span_m"] == list(cloud_span)
    assert evidence["horizontal_limit_m"] == pytest.approx(2_226.4)
    assert evidence["vertical_limit_m"] == 500


def test_geometry_guard_requires_complete_source_gps(tmp_path: Path) -> None:
    """A missing selected GPS value cannot silently bypass the extent check."""

    (tmp_path / "images.json").write_text(
        json.dumps(
            [{"latitude": 38.0, "longitude": -122.0, "altitude": 100.0} for _ in range(3)]
        ),
        encoding="utf-8",
    )
    images = json.loads((tmp_path / "images.json").read_text())
    images[1].pop("longitude")
    (tmp_path / "images.json").write_text(json.dumps(images), encoding="utf-8")
    with pytest.raises(GeometryGuardError, match="GPS on every source image"):
        guard_project(tmp_path)
    module = Path(sys.modules[guard_project.__module__].__file__ or "")
    result = subprocess.run(
        [sys.executable, str(module), str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    evidence = json.loads((tmp_path / "odm_geometry_guard.json").read_text())
    assert evidence["status"] == "blocked"
    assert "GPS on every source image" in evidence["reason"]
