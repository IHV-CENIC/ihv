"""Regression coverage for the checked-in InfluxDB sensor notebooks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.influxdb import sensor_notebook, sensor_notebook_sources
from sensors.influxdb.notebook_generation.generate_sensor_notebooks import DEFINITIONS
from sensors.influxdb.notebook_generation.sensor_export_notebook import (
    EXPORT_FILENAME,
    PRIVATE_EXPORT_FILENAME,
    render_export_notebook,
)
from sensors.influxdb.notebook_generation.sensor_notebook_documents import (
    render_notebook,
)
from sensors.influxdb.sensor_notebook import (
    build_flux_query,
)
from sensors.influxdb.sensor_notebook_sources import (
    ATMOS41_DEVICE,
    ATMOS41_RAW_MEASUREMENT,
    SensorNotebookKind,
    decode_atmos41_response,
    sensor_notebook_spec,
)


def test_sensor_source_contracts_have_one_direct_owner() -> None:
    """Prevent the generic notebook runtime from becoming a source-contract facade."""
    assert "SensorNotebookKind" in sensor_notebook_sources.__all__
    assert "sensor_notebook_spec" in sensor_notebook_sources.__all__
    assert not any(
        hasattr(sensor_notebook_sources, name)
        for name in (
            "atmos41_spec",
            "em500_spec",
            "se01_spec",
            "se0x_spec",
            "sensecap_spec",
        )
    )
    assert not hasattr(sensor_notebook, "sensor_notebook_spec")
    assert not hasattr(sensor_notebook, "decode_atmos41_response")


def test_flux_query_uses_exact_devices_measurements_and_value_field() -> None:
    """Keep notebook queries on exact live tag and measurement contracts."""
    spec = sensor_notebook_spec("em500", "EM500-CO2-915M-1", "EM500-CO2-915M-2")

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
        build_flux_query(
            sensor_notebook_spec("em500", "EM500-CO2-915M-1"),
            range_start=range_start,
        )


def test_sensor_specs_match_the_live_influx_contracts() -> None:
    """Pin audited device identities and measurement mappings."""
    atmos41 = sensor_notebook_spec("atmos41")
    assert atmos41.title == "ATMOS 41 at block I"
    assert atmos41.device_names == (ATMOS41_DEVICE,)
    assert ATMOS41_DEVICE == "SDI-12-LS-US915-3"
    assert atmos41.measurement_labels == ((ATMOS41_RAW_MEASUREMENT, "raw_response"),)

    em500 = sensor_notebook_spec("em500", "EM500-CO2-915M-1")
    assert em500.title == "EM500 CO2 sensors"
    assert em500.measurement_labels == (
        ("device_frmpayload_data_co2", "co2_ppm"),
        ("device_frmpayload_data_humidity", "relative_humidity_percent"),
        ("device_frmpayload_data_pressure", "pressure_hpa"),
        ("device_frmpayload_data_temperature", "air_temperature_c"),
    )

    se01 = sensor_notebook_spec("se01", "SE01-LS-4")
    assert se01.title == "SE01-LS-4"
    assert se01.measurement_labels == (
        ("device_frmpayload_data_conduct_SOIL", "conductivity_us_cm"),
        ("device_frmpayload_data_temp_SOIL", "soil_temperature_c"),
        ("device_frmpayload_data_water_SOIL", "soil_water_content_percent"),
    )

    se0x = sensor_notebook_spec("se0x")
    assert se0x.title == "SE0X-LS-1"
    assert se0x.device_names == ("SE0X-LS-1",)
    assert se0x.measurement_labels == tuple(
        pair
        for index in range(1, 5)
        for pair in (
            (
                f"device_frmpayload_data_conduct_SOIL{index}",
                f"probe_{index}_conductivity_us_cm",
            ),
            (
                f"device_frmpayload_data_temp_SOIL{index}",
                f"probe_{index}_soil_temperature_c",
            ),
            (
                f"device_frmpayload_data_water_SOIL{index}",
                f"probe_{index}_soil_water_content_percent",
            ),
        )
    )

    sensecap = sensor_notebook_spec("sensecap", "SenseCAP-S2103-CO2-1")
    assert sensecap.title == "SenseCAP-S2103-CO2-1"
    assert sensecap.measurement_labels == (
        ("device_frmpayload_data_messages_0_measurementValue", "air_temperature_c"),
        (
            "device_frmpayload_data_messages_1_measurementValue",
            "relative_humidity_percent",
        ),
        ("device_frmpayload_data_messages_2_measurementValue", "co2_ppm"),
    )


@pytest.mark.parametrize("kind", ["se01", "sensecap"])
def test_single_device_sensor_kinds_require_one_device_name(
    kind: SensorNotebookKind,
) -> None:
    """Fail closed when a source kind cannot resolve its exact device identity."""
    with pytest.raises(
        ValueError,
        match=rf"{kind} sensor notebook kind requires one device name",
    ):
        sensor_notebook_spec(kind)


def test_se0x_sensor_kind_rejects_multiple_device_names() -> None:
    """Keep the four-probe notebook scoped to one exact device."""
    with pytest.raises(
        ValueError,
        match="se0x sensor notebook kind requires one device name",
    ):
        sensor_notebook_spec("se0x", "SE0X-LS-1", "SE0X-LS-2")


def test_atmos_sensor_kind_rejects_device_identity_overrides() -> None:
    """Keep the deployed block-I ATMOS identity owned by the source contract."""
    with pytest.raises(
        ValueError,
        match="atmos41 sensor notebook kind owns its device identity",
    ):
        sensor_notebook_spec("atmos41", "other-device")


def test_sensor_notebook_kind_rejects_unknown_sources() -> None:
    """Fail closed before constructing a partial source contract."""
    with pytest.raises(ValueError, match="unsupported sensor notebook kind: unknown"):
        sensor_notebook_spec("unknown")  # type: ignore[arg-type]


def test_named_device_notebooks_require_personal_credentials(monkeypatch) -> None:
    """A raw named-device read must not fall back to a published shared token."""
    monkeypatch.delenv("INFLUXDB_TOKEN", raising=False)
    assert not hasattr(sensor_notebook, "PUBLIC_READ_TOKEN")
    with pytest.raises(RuntimeError, match="personal"):
        sensor_notebook.load_sensor_frame(sensor_notebook_spec("em500", "example"))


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
    notebook_dir = Path("notebooks/sensor-notebooks")
    expected_names = {definition.filename for definition in DEFINITIONS} | {
        EXPORT_FILENAME,
        PRIVATE_EXPORT_FILENAME,
        "sensor-data-analysis.ipynb",
    }

    assert {path.name for path in notebook_dir.glob("*.ipynb")} == expected_names
    for definition in DEFINITIONS:
        document = json.loads((notebook_dir / definition.filename).read_text())
        assert document == render_notebook(definition)
        assert len(document["cells"]) == 3
        code_cells = [cell for cell in document["cells"] if cell["cell_type"] == "code"]
        assert all(cell["execution_count"] is None for cell in code_cells)
        assert all(cell["outputs"] == [] for cell in code_cells)
        assert "personal" in json.dumps(document)


def test_export_notebook_matches_generator() -> None:
    """Keep the checked-in export notebook equal to its generator output."""
    path = Path("notebooks/sensor-notebooks") / EXPORT_FILENAME
    assert json.loads(path.read_text()) == render_export_notebook()
