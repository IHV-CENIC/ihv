"""Print repair-value readback and require every planned value to be restored."""

import json
from pathlib import Path
from psycopg2.extras import register_uuid
from sensors.reconciliation.sensor_store_connections import (
    connect_map_postgres,
    connect_thingsboard,
)
from sensors.reconciliation.reconcile_sensor_store_parity import plan_thingsboard_repairs
from sensors.thingsboard.diagnostics.repair_value_readback import read_repair_value_report

register_uuid()
tb = connect_thingsboard()
pg = connect_map_postgres(readonly=True)
records, skipped = plan_thingsboard_repairs(
    json.loads(Path("/input/parity.json").read_text()), pg, tb
)
report = read_repair_value_report(tb, records, skipped_nested_fields=len(skipped))
print(json.dumps(report, indent=2))
assert not report["conflicts"]

assert report["existingEqualValues"] == report["values"], "Missing restored values"
