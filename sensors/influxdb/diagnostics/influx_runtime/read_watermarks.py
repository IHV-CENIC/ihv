import json
import runpy

m = runpy.run_module("sensors.influxdb.runtime.bridge", run_name="read_watermarks")
with m["pg"]() as connection, connection.cursor() as cursor:
    cursor.execute(
        "SELECT bucket,watermark,updated_at FROM telemetry.bridge_state ORDER BY bucket"
    )
    print(json.dumps(cursor.fetchall(), default=str))
