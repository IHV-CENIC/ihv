from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_device_queries import fetch_device_infos
from sensors.thingsboard.thingsboard_transport import session_request

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
print("Read endpoint:", s.base_url)
d = next(
    x for x in fetch_device_infos(s, page_size=100) if x.get("name") == "NWS KSTS Reference"
)
id = entity_id_from_item(d)
print("Device", id)
end = datetime.now(timezone.utc)
q = urlencode(
    dict(
        keys="airTemperature,relativeHumidity",
        startTs=int((end - timedelta(hours=25)).timestamp() * 1000),
        endTs=int(end.timestamp() * 1000),
        agg="NONE",
        limit=2000,
        orderBy="DESC",
    )
)
p = session_request(
    s, path=f"/api/plugins/telemetry/DEVICE/{id}/values/timeseries?{q}", method="GET"
)
print("Stored field counts:", {k: len(v) for k, v in p.items()})
assert p and all(p.get(k) for k in ["airTemperature", "relativeHumidity"]), (
    "No recent stored weather readings"
)
print("PASS")
