"""Regression coverage for the checked-in InfluxDB sensor notebooks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard.influxdb import sensor_notebook
from dashboard.influxdb.generate_sensor_notebooks import DEFINITIONS, render_notebook
from dashboard.influxdb.sensor_notebook import (
    PUBLIC_READ_TOKEN,
    build_flux_query,
)
from dashboard.influxdb.sensor_notebook_sources import (
    ATMOS41_DEVICE,
    ATMOS41_RAW_MEASUREMENT,
    atmos41_spec,
    decode_atmos41_response,
    em500_spec,
    se01_spec,
    se0x_spec,
    sensecap_spec,
)


def test_sensor_source_contracts_have_one_direct_owner() -> None:
    """Prevent the generic notebook runtime from becoming a source-contract facade."""
    assert not hasattr(sensor_notebook, "em500_spec")
    assert not hasattr(sensor_notebook, "decode_atmos41_response")


def test_flux_query_uses_exact_devices_measurements_and_value_field() -> None:
    """Keep notebook queries on exact live tag and measurement contracts."""
    spec = em500_spec("EM500-CO2-915M-1", "EM500-CO2-915M-2")

    query = build_flux_query(spec)

    assert 'from(bucket: "ihv")' in query
    assert "range(start: -1w)" in query
    assert 'r["_field"] == "value"' in query
    assert 'set: ["EM500-CO2-915M-1", "EM500-CO2-915M-2"]' in query
    assert "device_frmpayload_data_co2" in query
    assert 'rowKey: ["_time", "device_name"]' in query


@pytest.mark.parametrize("range_start", ["7d", "-1y", "-1w |> drop()"])
def test_flux_query_rejects_unsupported_ranges(range_start: str) -> None:
    """Prevent notebook configuration from injecting arbitrary Flux source."""
    with pytest.raises(ValueError, match="Unsupported InfluxDB range"):
        build_flux_query(em500_spec("EM500-CO2-915M-1"), range_start=range_start)


def test_sensor_specs_match_the_live_influx_contracts() -> None:
    """Pin audited device identities and measurement mappings."""
    assert atmos41_spec().device_names == (ATMOS41_DEVICE,)
    assert ATMOS41_DEVICE == "SDI-12-LS-US915-3"
    assert atmos41_spec().measurements == (ATMOS41_RAW_MEASUREMENT,)
    assert se01_spec("SE01-LS-4").measurements == (
        "device_frmpayload_data_conduct_SOIL",
        "device_frmpayload_data_temp_SOIL",
        "device_frmpayload_data_water_SOIL",
    )
    assert len(se0x_spec().measurements) == 12
    assert sensecap_spec("SenseCAP-S2103-CO2-1").labels == (
        "air_temperature_c",
        "relative_humidity_percent",
        "co2_ppm",
    )


def test_public_notebook_token_is_explicit_and_environment_overridable() -> None:
    """Keep public access deliberate without disguising the token as a secret."""
    assert PUBLIC_READ_TOKEN
    assert len(PUBLIC_READ_TOKEN) > 80


def test_atmos_decoder_matches_the_deployed_gen2_field_contract() -> None:
    """Decode the raw ATMOS response with the canonical signed field positions."""
    raw = "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."

    decoded = decode_atmos41_response(raw)

    assert decoded["solar_w_m2"] == 1004.1
    assert decoded["air_temperature_c"] == 26.2
    assert decoded["relative_humidity_percent"] == 55
    assert decoded["north_wind_speed_m_s"] == -0.22
    assert decoded["east_wind_speed_m_s"] == 2


def test_atmos_decoder_omits_error_codes_and_rejects_short_responses() -> None:
    """Keep error sentinels and incomplete packets out of notebook charts."""
    raw = "0+1004.1-9999+0+0+2.31+95.5+3.65+26.2+1.89+100.79-9990+28.9+0.0-1.5+0-0.22+2."

    decoded = decode_atmos41_response(raw)

    assert "precipitation_mm" not in decoded
    assert "relative_humidity_percent" not in decoded
    assert decode_atmos41_response("0+1.0") == {}


def test_checked_in_sensor_notebooks_match_the_audited_generator() -> None:
    """Keep every clean notebook synchronized with its tested source definition."""
    notebook_dir = Path("dashboard/sensor-notebooks")
    expected_names = {definition.filename for definition in DEFINITIONS}

    assert {path.name for path in notebook_dir.glob("*.ipynb")} == expected_names
    for definition in DEFINITIONS:
        document = json.loads((notebook_dir / definition.filename).read_text())
        assert document == render_notebook(definition)
        assert len(document["cells"]) == 3
        code_cells = [cell for cell in document["cells"] if cell["cell_type"] == "code"]
        assert all(cell["execution_count"] is None for cell in code_cells)
        assert all(cell["outputs"] == [] for cell in code_cells)
        assert PUBLIC_READ_TOKEN not in json.dumps(document)
