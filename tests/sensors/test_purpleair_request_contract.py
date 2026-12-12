"""Pin PurpleAir field ordering and keep history planning independent of transport."""

from pathlib import Path
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

from sensors.purpleair import request_contract, source
from sensors.purpleair.historical import request_plan as historical_request_plan


def test_live_and_history_requests_preserve_ordered_fields():
    """Live metadata precedes the same telemetry sequence retained by history caches."""
    telemetry = (
        "rssi,uptime,humidity,temperature,pressure,pm1.0_cf_1_a,pm1.0_cf_1_b,"
        "pm2.5_cf_1_a,pm2.5_cf_1_b,pm10.0_cf_1_a,pm10.0_cf_1_b,pm1.0_atm_a,"
        "pm1.0_atm_b,pm2.5_atm_a,pm2.5_atm_b,pm10.0_atm_a,pm10.0_atm_b"
    )
    metadata = (
        "name,last_seen,firmware_version,hardware,location_type,confidence,"
        "channel_flags,channel_state,"
    )
    assert request_contract.HISTORICAL_FIELDS == tuple(telemetry.split(","))
    assert request_contract.API_FIELDS == tuple((metadata + telemetry).split(","))
    assert source.api_sensor_url(286076) == (
        "https://api.purpleair.com/v1/sensors/286076?fields=" + metadata + telemetry
    )
    window = historical_request_plan.HistoryWindow(10, 100, 200)
    query = parse_qs(urlsplit(historical_request_plan.history_url(286076, window)).query)
    assert query == {
        "start_timestamp": ["100"],
        "end_timestamp": ["200"],
        "average": ["10"],
        "fields": [telemetry],
    }
    assert not {"API_FIELDS", "PURPLEAIR_API_URL"}.intersection(vars(source))
    assert "HISTORICAL_FIELDS" not in vars(historical_request_plan)


def test_history_planning_does_not_import_live_transport():
    """An inert planning import does not load live source readers or HTTP transport."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from sensors.purpleair.historical import request_plan; "
            "assert 'sensors.purpleair.source' not in sys.modules; "
            "assert 'sensors.transport.http_transport' not in sys.modules; "
            "assert request_plan.plan_history_windows()",
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
