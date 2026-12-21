"""Provide fresh CSV source rows and decoded observations for analysis contracts."""

import csv

import pytest

from sensors.influxdb import sensor_csv_analysis as analysis
from sensors.influxdb import sensor_csv_decoding as decoding
from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache


@pytest.fixture
def sensor_csv(tmp_path):
    """Include aliases, native-tag copies, conflicts, status faults, and partial fields."""
    rows = []

    def add(device, measurement, value, hour=0, block="P", slope="upslope", minute=0):
        """Append one native CSV row with explicit time and location metadata."""
        rows.append(
            {
                "timestamp": f"2026-03-21T{hour + 8:02d}:{minute:02d}:00Z",
                "device_name": device,
                "measurement": measurement,
                "value": value,
                "block": block,
                "slope": slope,
                "source_tags_json": "{}",
                "value_type": "string",
            }
        )

    water = "device_frmpayload_data_water_SOIL1"
    for hour in range(6):
        add("SE0X-LS-1", water, str(20 + hour), hour)
        add("SE0X-LS-1", "device_frmpayload_data_water_SOIL2", str(30 + hour), hour)
        add("SE0X-LS-1", "device_frmpayload_data_temp_SOIL1", "18", hour)
        add("SDI-12-LS-US915-1", analysis.RAW, f"{-400 - 10 * hour}.0 18.5v", hour)
    add("SE0X-LS-1", water, "20")  # Native tag duplicate cannot weight a median.
    add("SE0X-LS-1", water, "100", minute=30)
    add("SDI-12-LS-US915-1", analysis.DIRECT, "-400.0 18.5v")
    add("SE0X-LS-1", water, "28", hour=1)  # Conflicting exact key.
    add("SE0X-LS-1", analysis.FLAG, "0", hour=2)
    add("SE0X-LS-1", water, "101", hour=6)
    add("SDI-12-LS-US915-4", analysis.RAW, "0.0 16.2v", block="B North")
    add("SDI-12-LS-US915-2", analysis.RAW, "0.0462 81", block="Cc")
    add("SDI-12-LS-US915-2", analysis.RAW, "-1917.2 1", block="Cc", hour=7)
    atmos = "0+1004.1+0.125+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I")
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I")
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I", minute=30)
    add("unknown", "counter", "1", block="X")
    path = tmp_path / "sensors.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def load(path, tmp_path):
    """Read the fixture through a fresh analysis cache and decode its selected rows.

    Args:
        path: Native CSV fixture to read without modification.
        tmp_path: Directory that holds the analysis cache.

    Returns:
        The dataset, decoded observations, and the one-day selection.
    """
    selection = analysis.CsvSelection(
        start="2026-03-21T00:00:00-07:00", stop="2026-03-22T00:00:00-07:00"
    )
    data = AnalysisCache(path, tmp_path / "cache", progress=lambda _: None).read(selection)
    observations = decoding.decode_observations(data.raw)
    return data, observations, selection
