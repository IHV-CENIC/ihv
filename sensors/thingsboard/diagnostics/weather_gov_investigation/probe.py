import json
import base64
import subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import session_request
from sensors.thingsboard.weather_gov.observations import fetch_station_observations
from sensors.thingsboard.weather_gov.telemetry import observation_telemetry_records
from sensors.thingsboard.thingsboard_device_telemetry import upload_telemetry

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
path = "/api/ruleChain/ddc7ed70-af5a-11f0-9290-07ec1ba25b56/metadata"
m = session_request(s, path=path, method="GET")
Path("tmp/weather-gov-investigation/rules-before.json").write_text(json.dumps(m))
for n in m["nodes"]:
    if n["name"] in ["Documented sensor sentinel sanitizer", "ATMOS 41 raw payload filter"]:
        n["debugSettings"] = {**(n.get("debugSettings") or {}), "failuresEnabled": True}
session_request(s, path="/api/ruleChain/metadata", method="POST", payload=m)
end = datetime.now(timezone.utc)
records = observation_telemetry_records(
    fetch_station_observations("KSTS", start=end - timedelta(hours=2), end=end)
)[-2:]
Path("tmp/weather-gov-investigation/probe-records.json").write_text(json.dumps(records))
sec = json.loads(
    subprocess.check_output(
        [
            "kubectl",
            "-n",
            "ihv-cenic",
            "get",
            "secret",
            "ihv-weather-gov-reference",
            "-o",
            "json",
        ]
    )
)
token = base64.b64decode(sec["data"]["thingsboard-device-token"]).decode()
print(
    "Submitted real records:",
    upload_telemetry(
        thingsboard_url=s.base_url, access_token=token, records=records, batch_size=2
    ),
)
