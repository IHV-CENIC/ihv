from sensors.influxdb.runtime import bridge, bridge_store, bridge_mapping
from sensors.influxdb.runtime.runtime_support import utc_second_stamp
import json
from datetime import timedelta

with bridge_store.timescale_connection() as connection, connection.cursor() as cursor:
    cursor.execute("SET TRANSACTION READ ONLY")
    cursor.execute("SELECT organization,bucket FROM telemetry.bridge_targets ORDER BY 1,2")
    targets = [bridge_store.BucketTarget(*row) for row in cursor.fetchall()]
    with bridge.create_influx_client() as client:
        for target in targets:
            cursor.execute(
                (
                    "SELECT time,device_id,measurement_name,value,value_text,tags,bucket,o"
                    "rganization FROM telemetry.bridge_points WHERE organization=%s AND bu"
                    "cket=%s ORDER BY time LIMIT 1"
                ),
                target,
            )
            row = cursor.fetchone()
            assert row is not None, target
            start = row[0].replace(microsecond=0)
            query = (
                "from(bucket: "
                f"{json.dumps(target.bucket)}"
                ") |> range(start: "
                f"{utc_second_stamp(start)}"
                ", stop: "
                f"{utc_second_stamp(start + timedelta(seconds=1))}"
                ")"
            )
            matches = []
            for table in client.query_api().query(query, org=target.organization):
                for record in table.records:
                    mapped = bridge_mapping.record_to_row(record, target)
                    if (
                        mapped[:5] == row[:5]
                        and mapped[5].adapted == row[5]
                        and mapped[6:] == row[6:]
                    ):
                        matches.append(record)
            assert matches, f"no source match for {target.label}"
            print(
                target.label,
                (
                    "PASS persisted timestamp, device, measurement, value, tags and target"
                    " match primary"
                ),
                flush=True,
            )
