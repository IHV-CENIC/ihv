"""Regression tests for the field-capture planning helper."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from gis.field_capture import (
    analyze_drone_schedule_inputs,
    i360_calibration,
    i360_duration_sources,
    i360_report_sources,
)
from gis.field_capture.drone_schedule_inputs_sources import classify_style, parse_style_color
from gis.field_capture.i360_duration_sources import parse_i360_duration_dumps
from gis.field_capture.i360_report_sources import (
    parse_i360_report_candidates,
)


def test_parse_style_color_resolves_style_map_normal_pair() -> None:
    """Resolve block style colors through the shared KML style-selector path."""
    document = ET.fromstring(
        """<Document xmlns="http://www.opengis.net/kml/2.2">
          <Style id="normal-style">
            <LineStyle><color>ff06ff21</color></LineStyle>
            <PolyStyle><color>8006ff21</color><fill>1</fill></PolyStyle>
          </Style>
          <StyleMap id="block-style">
            <Pair><key>highlight</key><styleUrl>#ignored-style</styleUrl></Pair>
            <Pair><key>normal</key><styleUrl>#normal-style</styleUrl></Pair>
          </StyleMap>
        </Document>"""
    )

    style = parse_style_color(document, "#block-style")

    assert style == {
        "line_color": "ff06ff21",
        "poly_color": "8006ff21",
        "fill": "1",
    }
    assert classify_style(style) == "green-shaded"


def test_parse_i360_duration_dumps_uses_filename_only(tmp_path: Path) -> None:
    """Load clip durations by basename even when the dump uses repo-relative paths."""

    dump_dir = tmp_path / "metadata_dumps"
    dump_dir.mkdir()
    (dump_dir / "sample.ffprobe.json").write_text(
        json.dumps(
            {
                "format": {
                    "filename": (
                        "splat/s3-mount/ihv-cenic/IHV_UPLOAD/_unsorted/"
                        "I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
                    ),
                    "duration": "1060.25",
                }
            }
        ),
        encoding="utf-8",
    )

    assert parse_i360_duration_dumps(dump_dir) == {"VID_20260107_120100_00_022.insv": 1060.25}


def test_parse_i360_report_candidates_keeps_video_point_chunks(tmp_path: Path) -> None:
    """Keep the report parser's block and point-range contract independent of calibration."""

    report_path = tmp_path / "i360-report.txt"
    report_path.write_text(
        "Set: /capture/VID_20260107_120100_00_022.insv\n"
        "Assigned blocks: H4\n"
        "Video point chunks:\n"
        "  - samples 10..12 -> H4 (3 samples)\n"
        "Filename chunks:\n",
        encoding="utf-8",
    )

    records = parse_i360_report_candidates((report_path,))

    assert records == {
        "VID_20260107_120100_00_022.insv": {
            "set": "/capture/VID_20260107_120100_00_022.insv",
            "file_name": "VID_20260107_120100_00_022.insv",
            "assigned_blocks": "H4",
            "video_point_chunks": [
                {"start": 10, "end": 12, "block": "H4", "count": 3},
            ],
            "report_path": "i360-report.txt",
        }
    }


def test_calibration_builder_uses_direct_evidence_source_owners() -> None:
    """Keep concrete source readers separate while owning complete calibration."""

    calibration_source = Path(i360_calibration.__file__).read_text(encoding="utf-8")
    retired_source_bundle = Path(i360_calibration.__file__).with_name(
        "i360_calibration_sources.py"
    )
    duration_owner = Path(i360_duration_sources.__file__)
    report_source_owner = Path(i360_report_sources.__file__)
    observation_owner = Path(i360_calibration.__file__).with_name(
        "i360_calibration_observations.py"
    )
    report_owner = Path(i360_calibration.__file__).with_name("i360_calibration_reporting.py")

    assert "from gis.field_capture.i360_duration_sources import" in calibration_source
    assert "from gis.field_capture.i360_report_sources import (" in calibration_source
    assert "def parse_i360_duration_dumps" not in calibration_source
    assert "def parse_i360_report_candidates" not in calibration_source
    assert "def collect_i360_calibration_evidence" not in calibration_source
    assert "def build_i360_calibration_report" not in calibration_source
    assert not retired_source_bundle.exists()
    assert "def parse_i360_duration_dumps" in duration_owner.read_text(encoding="utf-8")
    assert "def parse_i360_report_candidates" in report_source_owner.read_text(
        encoding="utf-8"
    )
    assert i360_duration_sources.__all__ == [
        "I360_METADATA_DUMPS",
        "parse_i360_duration_dumps",
    ]
    assert i360_report_sources.__all__ == [
        "I360_REPORT_CANDIDATES",
        "parse_i360_report_candidates",
    ]
    assert not observation_owner.exists()
    assert not report_owner.exists()
    assert i360_calibration.__all__ == ["build_i360_calibration"]


def test_complete_i360_calibration_classifies_and_aggregates_evidence(
    monkeypatch, tmp_path
) -> None:
    """Use only eligible timings for acreage rate while retaining overrides and exclusions."""

    report_path = tmp_path / "report.txt"
    report_path.write_text("retained source")
    monkeypatch.setattr(i360_calibration, "I360_REPORT_CANDIDATES", (report_path,))
    monkeypatch.setattr(
        i360_calibration,
        "parse_i360_report_candidates",
        lambda: {
            "included.insv": {
                "assigned_blocks": "H4",
                "report_path": "report.txt",
                "video_point_chunks": [{"block": "H4"}],
            },
            "excluded.insv": {
                "assigned_blocks": "H5",
                "report_path": "report.txt",
                "video_point_chunks": [{"block": "H5"}],
            },
        },
    )
    monkeypatch.setattr(
        i360_calibration,
        "parse_i360_duration_dumps",
        lambda: {
            "included.insv": 600.0,
            "excluded.insv": 1200.0,
        },
    )
    monkeypatch.setattr(
        i360_calibration,
        "_I360_ACREAGE_CALIBRATION_EXCLUSIONS",
        {
            "H5": "not a validated full-block pass",
        },
    )
    monkeypatch.setattr(
        i360_calibration,
        "_MANUAL_I360_OBSERVATIONS",
        {
            "H4": (
                {
                    "duration_minutes": 20.0,
                    "source": "manual validation",
                    "use_for_calibration": False,
                },
            ),
        },
    )
    report = i360_calibration.build_i360_calibration(
        {"H4": {"acres": 2.0}, "H5": {"acres": 4.0}},
        drone_minutes_per_acre=2.5,
    )
    assert report["report_candidates"] == ["report.txt"]
    assert report["duration_dump_count"] == 2
    assert report_path.read_text() == "retained source"

    assert report["minutes_per_acre"] == 5.0
    assert report["relative_to_drone_rate"] == 2.0
    assert report["calibration_observation_count"] == 1
    assert report["manual_observation_count"] == 1
    assert report["observed_minutes_by_block"] == {"H4": 15.0}
    assert report["excluded_observations"] == [
        {
            **report["all_observations"][1],
            "exclusion_reason": "not a validated full-block pass",
        }
    ]


@pytest.fixture
def schedule_from_records(monkeypatch):
    """Build complete schedule inputs with isolated source and i360 adapters."""

    def build(blocks, sensors, i360):
        monkeypatch.setattr(analyze_drone_schedule_inputs, "parse_blocks", lambda: blocks)
        monkeypatch.setattr(
            analyze_drone_schedule_inputs, "parse_sensor_blocks", lambda: sensors
        )
        monkeypatch.setattr(
            analyze_drone_schedule_inputs,
            "build_i360_calibration",
            lambda _blocks, *, drone_minutes_per_acre: i360,
        )
        return analyze_drone_schedule_inputs.build_schedule_inputs()

    return build


def test_complete_schedule_ranks_blocks_and_builds_cadence(schedule_from_records) -> None:
    """Rank blocks and calculate cumulative cadence through complete schedule inputs."""
    blocks = {
        "P": {"acres": 2.0, "style_class": "other"},
        "I": {"acres": 0.5, "style_class": "other"},
        "G": {"acres": 1.0, "style_class": "green-shaded"},
    }
    sensor_blocks = {"P": ["soil-1"], "I": ["weather-1"]}
    report = schedule_from_records(
        blocks,
        sensor_blocks,
        {"minutes_per_acre": 4.0, "observed_minutes_by_block": {"G": 7.0}},
    )
    calibration = report["calibration"]
    ranked_blocks = report["ranked_blocks"]
    style_counts = report["style_counts"]
    tier_summaries = report["tier_summaries"]
    cadence_scenarios = report["cadence_scenarios"]

    assert calibration["minutes_per_acre"] == 26.0
    assert style_counts == {"other": 2, "green-shaded": 1}
    assert [item["block"] for item in ranked_blocks] == ["P", "G", "I"]
    assert [item["priority_tier"] for item in ranked_blocks] == [1, 2, 3]
    assert tier_summaries[1]["cumulative_minutes"] == 47.0
    assert tier_summaries[1]["cumulative_i360_minutes"] == 15.0
    assert cadence_scenarios[0]["tiers"][1]["weeks_per_cycle"] == 47.0 / 480.0


def test_complete_schedule_reproduces_checked_in_payload(schedule_from_records) -> None:
    """Preserve every cached planning record while moving policy between owners."""
    payload_path = Path(analyze_drone_schedule_inputs.__file__).with_name(
        "drone_schedule_inputs.json"
    )
    expected = json.loads(payload_path.read_text(encoding="utf-8"))
    blocks = {
        item["block"]: {
            "acres": item["acres"],
            "style_class": item["style_class"],
        }
        for item in expected["ranked_blocks"]
    }
    assert (
        schedule_from_records(blocks, expected["sensor_blocks"], expected["i360_calibration"])
        == expected
    )


def test_schedule_inputs_keep_partial_planning_stages_private() -> None:
    """Expose complete schedule construction after retiring policy stage modules."""
    assert analyze_drone_schedule_inputs.__all__ == ["build_schedule_inputs", "main"]
    for name in (
        "build_drone_calibration",
        "build_ranked_blocks",
        "build_tier_summaries",
        "build_cadence_scenarios",
    ):
        assert not hasattr(analyze_drone_schedule_inputs, name)
    for name in ("drone_schedule_blocks.py", "drone_schedule_cadence.py"):
        assert not Path(analyze_drone_schedule_inputs.__file__).with_name(name).exists()


@pytest.mark.parametrize("failed_source", ["report", "duration"])
def test_calibration_source_failures_keep_read_order(monkeypatch, failed_source):
    """Propagate a source failure before a later source or report can run."""
    calls = []

    def reports():
        calls.append("report")
        if failed_source == "report":
            raise OSError("report failed")
        return {}

    def durations():
        calls.append("duration")
        raise OSError("duration failed")

    monkeypatch.setattr(i360_calibration, "parse_i360_report_candidates", reports)
    monkeypatch.setattr(i360_calibration, "parse_i360_duration_dumps", durations)
    with pytest.raises(OSError, match=failed_source + " failed"):
        i360_calibration.build_i360_calibration({}, drone_minutes_per_acre=0)
    assert calls == (["report"] if failed_source == "report" else ["report", "duration"])


def test_calibration_empty_evidence_and_detached_results(monkeypatch):
    """Keep empty totals and prevent result changes from mutating maintained evidence."""
    monkeypatch.setattr(i360_calibration, "parse_i360_report_candidates", lambda: {})
    monkeypatch.setattr(i360_calibration, "parse_i360_duration_dumps", lambda: {})
    empty = i360_calibration.build_i360_calibration({}, drone_minutes_per_acre=0)
    assert empty["observation_count"] == 0
    assert empty["minutes_per_acre"] == empty["relative_to_drone_rate"] == 0
    first = i360_calibration.build_i360_calibration(
        {"H4": {"acres": 2}}, drone_minutes_per_acre=0
    )
    assert first["minutes_per_acre"] == 22.5
    assert first["observed_minutes_by_block"] == {"H4": 45}
    first["all_observations"][0]["source_note"] = "changed result"
    first["notes"].clear()
    second = i360_calibration.build_i360_calibration(
        {"H4": {"acres": 2}}, drone_minutes_per_acre=0
    )
    assert second["all_observations"][0]["source_note"] == "manual full-block walk covering H4"
    assert second["notes"]
