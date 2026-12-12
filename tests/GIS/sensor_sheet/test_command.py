"""Regression coverage for the shared GIS sensor-sheet command lifecycle."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from GIS.sensor_sheet import enrich as enrich_sensor_sheet
from GIS.sensor_sheet import generate_device_block_map
from GIS.sensor_sheet.command import (
    DEFAULT_SENSOR_CSV,
    DEFAULT_THINGSBOARD_CONFIG,
    build_sensor_sheet_command,
)


def test_shared_command_parses_sensor_sources_inventory_and_output(tmp_path: Path) -> None:
    """Preserve shared defaults and the enrichment-only inventory option."""

    captured: list[Namespace] = []
    output_path = tmp_path / "enriched.csv"
    inventory_path = tmp_path / "inventory.xlsx"
    command = build_sensor_sheet_command(
        captured.append,
        default_output=output_path,
        default_inventory=inventory_path,
        failure_label="Fixture generation",
    )

    assert command([]) == 0
    assert len(captured) == 1
    assert captured[0].csv == DEFAULT_SENSOR_CSV
    assert captured[0].inventory == inventory_path
    assert captured[0].config == DEFAULT_THINGSBOARD_CONFIG
    assert captured[0].page_size == 100
    assert captured[0].output == output_path


@pytest.mark.parametrize(
    "error",
    [
        HTTPError("https://example.test", 500, "server error", None, None),
        URLError("connection refused"),
        OSError("unreadable source"),
        ValueError("invalid record"),
    ],
)
def test_shared_command_reports_expected_source_failures(
    error: Exception,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Map each maintained source failure to the command's exact stderr and exit status."""

    def fail(_args: Namespace) -> None:
        raise error

    command = build_sensor_sheet_command(
        fail,
        default_output=tmp_path / "output.json",
        failure_label="Fixture generation",
    )

    assert command([]) == 1
    assert capsys.readouterr().err == f"Fixture generation failed: {error}\n"


def test_sensor_sheet_entrypoints_compose_the_shared_command_owner(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep both command-specific operations wired to the shared parsed arguments."""

    csv_path = tmp_path / "sensors.csv"
    inventory_path = tmp_path / "inventory.xlsx"
    config_path = tmp_path / "thingsboard.yaml"
    enriched_path = tmp_path / "enriched.csv"
    mapping_path = tmp_path / "mapping.json"
    enrichment_calls: list[dict[str, object]] = []
    mapping_calls: list[dict[str, object]] = []
    writes: list[tuple[Path, object]] = []

    monkeypatch.setattr(
        enrich_sensor_sheet,
        "enrich_sheet",
        lambda **kwargs: enrichment_calls.append(kwargs),
    )
    monkeypatch.setattr(
        generate_device_block_map,
        "collect_mapping",
        lambda **kwargs: mapping_calls.append(kwargs) or {"devices": []},
    )
    monkeypatch.setattr(
        generate_device_block_map,
        "write_json",
        lambda path, payload: writes.append((path, payload)),
    )

    assert (
        enrich_sensor_sheet.main(
            [
                "--csv",
                str(csv_path),
                "--inventory",
                str(inventory_path),
                "--config",
                str(config_path),
                "--page-size",
                "25",
                "--output",
                str(enriched_path),
            ]
        )
        == 0
    )
    assert (
        generate_device_block_map.main(
            [
                "--csv",
                str(csv_path),
                "--config",
                str(config_path),
                "--page-size",
                "50",
                "--output",
                str(mapping_path),
            ]
        )
        == 0
    )

    assert enrichment_calls == [
        {
            "csv_path": csv_path,
            "inventory_path": inventory_path,
            "thingsboard_config_path": config_path,
            "page_size": 25,
            "output_path": enriched_path,
        }
    ]
    assert mapping_calls == [
        {"csv_path": csv_path, "config_path": config_path, "page_size": 50}
    ]
    assert writes == [(mapping_path, {"devices": []})]
    for command_module in (enrich_sensor_sheet, generate_device_block_map):
        assert "HTTPError" not in command_module.__dict__
        assert "URLError" not in command_module.__dict__
        assert "DEFAULT_CSV" not in command_module.__dict__
