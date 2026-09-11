import json
import os
from influxdb_client import InfluxDBClient
import psycopg2

start = "2026-02-01T00:00:00Z"
stop = "2026-02-02T00:00:00Z"
org = os.environ["INFLUXDB_ORG"]
bucket = "ihv"
with psycopg2.connect(
    host=os.environ["POSTGRES_HOST"],
    dbname=os.environ["POSTGRES_DB"],
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    sslmode="require",
    connect_timeout=10,
) as con:
    with con.cursor() as cur:
        cur.execute("set statement_timeout='20s'")
        cur.execute(
            (
                "select measurement_name,count(*) from telemetry.bridge_points where organ"
                "ization=%s and bucket=%s and time >= %s and time < %s group by measuremen"
                "t_name order by count(*) desc"
            ),
            (org, bucket, start, stop),
        )
        pg = dict(cur.fetchall())
print("postgres_day", json.dumps(pg), flush=True)
q = (
    "from(bucket: "
    f"{json.dumps(bucket)}"
    ") |> range(start: "
    f"{start}"
    ", stop: "
    f"{stop}"
    ') |> count() |> group(columns:["_measurement","_field"]) |> sum()'
)
with InfluxDBClient(
    url=os.environ["INFLUXDB_URL"], token=os.environ["INFLUXDB_TOKEN"], org=org, timeout=60000
) as client:
    rows = {
        r.get_measurement() + "." + r.get_field(): int(r.get_value())
        for t in client.query_api().query(q)
        for r in t.records
    }
print("influx_day", json.dumps(rows), flush=True)
print(
    "comparison",
    json.dumps(
        {
            "start": start,
            "stop": stop,
            "bucket": bucket,
            "postgres_fields": sum(pg.values()),
            "influx_fields": sum(rows.values()),
            "fields_match": pg == rows,
        }
    ),
    flush=True,
)
