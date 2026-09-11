import json
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlencode
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import session_request
from sensors.thingsboard.weather_gov_observations import fetch_station_observations
from sensors.thingsboard.weather_gov_telemetry import observation_telemetry_records

p = Path("tmp/weather-gov-investigation/expected.json")
if not p.exists():
    start = datetime.fromisoformat("2026-09-06T13:00:00+00:00")
    end = datetime.now(timezone.utc)
    records = observation_telemetry_records(
        fetch_station_observations("KSTS", start=start, end=end)
    )
    p.write_text(json.dumps(records))
records = json.loads(p.read_text())
expected = {(r["ts"], k): v for r in records for k, v in r["values"].items()}
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
q = urlencode(
    dict(
        keys="airTemperature,relativeHumidity",
        startTs=min(r["ts"] for r in records),
        endTs=max(r["ts"] for r in records) + 1,
        agg="NONE",
        limit=10000,
        orderBy="DESC",
        useStrictDataTypes="true",
    )
)
data = session_request(
    s,
    path="/api/plugins/telemetry/DEVICE/30ce38f0-8b72-11f1-8f07-39f8212df08f/values/timeseries?"
    + q,
    method="GET",
)
actual = {(r["ts"], k): float(r["value"]) for k, vs in data.items() for r in vs}
missing = set(expected) - set(actual)
different = [k for k in expected.keys() & actual.keys() if abs(expected[k] - actual[k]) > 1e-8]
report = dict(
    expectedRecords=len(records),
    expectedValues=len(expected),
    storedValues=len(actual),
    missingValues=len(missing),
    differentValues=len(different),
    latestExpected=datetime.fromtimestamp(
        max(r["ts"] for r in records) / 1000, timezone.utc
    ).isoformat(),
    latestStored=datetime.fromtimestamp(
        max((t for t, k in actual), default=0) / 1000, timezone.utc
    ).isoformat(),
)
print(json.dumps(report, indent=2))
Path("tmp/weather-gov-investigation/verification.json").write_text(
    json.dumps(report, indent=2)
)
assert not missing and not different, "Weather source/storage mismatch"
