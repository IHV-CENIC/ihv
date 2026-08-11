"""Regression tests for the field-capture planning helper."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.field_capture import (
    analyze_drone_schedule_inputs,
    drone_schedule_blocks,
    drone_schedule_cadence,
    i360_calibration,
    i360_duration_sources,
    i360_report_sources,
)
from GIS.field_capture.drone_schedule_blocks import (
    build_drone_calibration,
    build_ranked_blocks,
)
from GIS.field_capture.drone_schedule_cadence import (
    build_cadence_scenarios,
    build_tier_summaries,
)
from GIS.field_capture.drone_schedule_inputs_sources import classify_style, parse_style_color
from GIS.field_capture.i360_calibration_observations import (
    collect_i360_calibration_evidence,
)
from GIS.field_capture.i360_calibration_reporting import build_i360_calibration_report
from GIS.field_capture.i360_duration_sources import parse_i360_duration_dumps
from GIS.field_capture.i360_report_sources import (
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
    """Keep each source format, observation policy, and reporting outside composition."""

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

    assert "from GIS.field_capture.i360_duration_sources import" in calibration_source
    assert "from GIS.field_capture.i360_report_sources import (" in calibration_source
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
    assert "def collect_i360_calibration_evidence" in observation_owner.read_text(
        encoding="utf-8"
    )
    assert "def build_i360_calibration_report" in report_owner.read_text(encoding="utf-8")


def test_i360_calibration_direct_owners_classify_and_aggregate_evidence() -> None:
    """Use only eligible timings for acreage rate while retaining overrides and exclusions."""

    evidence = collect_i360_calibration_evidence(
        {
            "H4": {"acres": 2.0},
            "H5": {"acres": 4.0},
        },
        report_records={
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
        duration_seconds_by_file={
            "included.insv": 600.0,
            "excluded.insv": 1200.0,
        },
        acreage_exclusions={"H5": "not a validated full-block pass"},
        manual_observations={
            "H4": (
                {
                    "duration_minutes": 20.0,
                    "source": "manual validation",
                    "use_for_calibration": False,
                },
            )
        },
    )

    report = build_i360_calibration_report(
        evidence,
        report_candidate_names=["report.txt"],
        duration_dump_count=2,
        drone_minutes_per_acre=2.5,
    )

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


def test_direct_schedule_owners_rank_blocks_and_build_cadence() -> None:
    """Compose independent block and cadence policy from supplied records."""
    blocks = {
        "P": {"acres": 2.0, "style_class": "other"},
        "I": {"acres": 0.5, "style_class": "other"},
        "G": {"acres": 1.0, "style_class": "green-shaded"},
    }
    sensor_blocks = {"P": ["soil-1"], "I": ["weather-1"]}
    calibration = build_drone_calibration(blocks)

    ranked_blocks, style_counts = build_ranked_blocks(
        blocks,
        sensor_blocks,
        drone_minutes_per_acre=float(calibration["minutes_per_acre"]),
        i360_minutes_per_acre=4.0,
        observed_i360_minutes_by_block={"G": 7.0},
    )
    tier_summaries = build_tier_summaries(ranked_blocks)
    cadence_scenarios = build_cadence_scenarios(tier_summaries)

    assert calibration["minutes_per_acre"] == 26.0
    assert style_counts == {"other": 2, "green-shaded": 1}
    assert [item["block"] for item in ranked_blocks] == ["P", "G", "I"]
    assert [item["priority_tier"] for item in ranked_blocks] == [1, 2, 3]
    assert tier_summaries[1]["cumulative_minutes"] == 47.0
    assert tier_summaries[1]["cumulative_i360_minutes"] == 15.0
    assert cadence_scenarios[0]["tiers"][1]["weeks_per_cycle"] == 47.0 / 480.0


def test_direct_schedule_owners_reproduce_checked_in_payload() -> None:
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
    calibration = expected["calibration"]
    i360_calibration = expected["i360_calibration"]
    ranked_blocks, style_counts = build_ranked_blocks(
        blocks,
        expected["sensor_blocks"],
        drone_minutes_per_acre=float(calibration["minutes_per_acre"]),
        i360_minutes_per_acre=float(i360_calibration["minutes_per_acre"]),
        observed_i360_minutes_by_block=i360_calibration["observed_minutes_by_block"],
    )
    tier_summaries = build_tier_summaries(ranked_blocks)

    assert {
        "calibration": calibration,
        "i360_calibration": i360_calibration,
        "sensor_blocks": expected["sensor_blocks"],
        "style_counts": style_counts,
        "tier_summaries": tier_summaries,
        "cadence_scenarios": build_cadence_scenarios(tier_summaries),
        "ranked_blocks": ranked_blocks,
    } == expected


def test_schedule_input_command_keeps_only_source_and_output_orchestration() -> None:
    """Compose both policy owners directly and remove the aggregate planner."""
    command_source = Path(analyze_drone_schedule_inputs.__file__).read_text(encoding="utf-8")
    retired_planning_path = Path(analyze_drone_schedule_inputs.__file__).with_name(
        "drone_schedule_planning.py"
    )
    block_source = Path(drone_schedule_blocks.__file__).read_text(encoding="utf-8")
    cadence_source = Path(drone_schedule_cadence.__file__).read_text(encoding="utf-8")

    assert "from GIS.field_capture.drone_schedule_blocks import (" in command_source
    assert "from GIS.field_capture.drone_schedule_cadence import (" in command_source
    assert "def build_ranked_blocks" not in command_source
    assert "def build_tier_summaries" not in command_source
    assert 'if __name__ == "__main__":' in command_source
    assert command_source.count('if __name__ == "__main__":') == 1
    assert not retired_planning_path.exists()
    assert "def build_ranked_blocks" in block_source
    assert "def build_tier_summaries" in cadence_source
    assert "def build_cadence_scenarios" in cadence_source
    assert drone_schedule_blocks.__all__ == [
        "build_drone_calibration",
        "build_ranked_blocks",
    ]
    assert drone_schedule_cadence.__all__ == [
        "build_cadence_scenarios",
        "build_tier_summaries",
    ]
