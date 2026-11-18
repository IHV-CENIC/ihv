"""Exercise real optional notebook libraries with a deterministic query response."""

from pathlib import Path
from unittest.mock import patch
import matplotlib

import pandas as pd
from influxdb_client.client.query_api import QueryApi
from sensors.influxdb.sensor_notebook import load_sensor_frame, plot_sensor_frame
from sensors.influxdb.sensor_notebook_sources import (
    sensor_notebook_spec,
    expand_atmos41_frame,
)


def test_real_notebook_libraries(tmp_path: Path, monkeypatch) -> None:
    """Exercise actual client, Pandas normalization, ATMOS parsing, and Matplotlib output."""
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    monkeypatch.setenv("INFLUXDB_TOKEN", "test")
    monkeypatch.setenv("INFLUXDB_URL", "http://127.0.0.1:8086")
    spec = sensor_notebook_spec("em500", "EM500-CO2-915M-1", "EM500-CO2-915M-2")
    raw = pd.DataFrame(
        {
            "_time": ["2026-09-06T00:00:00Z", "2026-09-06T00:00:01Z"],
            "device_name": list(spec.device_names),
            "device_frmpayload_data_co2": [410.0, 420.0],
            "result": ["_result", "_result"],
        }
    )
    with patch.object(QueryApi, "query_data_frame", return_value=raw) as query:
        result = load_sensor_frame(spec)
        query.assert_called_once()
    assert result["co2_ppm"].tolist() == [410.0, 420.0]
    assert "result" not in result
    assert str(result["_time"].dtype).endswith("UTC]")
    figure = plot_sensor_frame(result, title=spec.title, columns=["co2_ppm"])
    assert len(figure.axes) == 1
    assert len(figure.axes[0].lines) == 2
    figure.savefig(tmp_path / "notebook-smoke.png")
    plt.close(figure)
    raw_atmos = (
        "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."
    )
    expanded = expand_atmos41_frame(pd.DataFrame({"raw_response": [raw_atmos]}))
    assert expanded.loc[0, "relative_humidity_percent"] == 55
    assert expanded.loc[0, "raw_response"] == raw_atmos
