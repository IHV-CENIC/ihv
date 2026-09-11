import json
import os
from influxdb_client import InfluxDBClient

start = "2026-02-01T00:00:00Z"
stop = "2026-02-02T00:00:00Z"
org = os.environ["INFLUXDB_ORG"]
bucket = "ihv"
q = (
    'import "influxdata/influxdb/schema"\nschema.measurements(bucket: "ihv", start: 2026-0'
    "1-22T00:00:00Z)"
)
with InfluxDBClient(
    url=os.environ["INFLUXDB_URL"], token=os.environ["INFLUXDB_TOKEN"], org=org, timeout=60000
) as client:
    print(json.dumps([r.get_value() for t in client.query_api().query(q) for r in t.records]))
