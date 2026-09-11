"""Print repair-value readback and require every planned value to be restored."""

import json
from pathlib import Path
from psycopg2.extras import register_uuid
from sensors.chirpstack.sensor_store_reconciliation_job import (
    _connect_postgres,
    _connect_thingsboard,
)
from sensors.chirpstack.reconcile_sensor_store_parity import plan_thingsboard_repairs
from sensors.thingsboard.diagnostics.repair_value_readback import read_repair_value_report

register_uuid()
tb = _connect_thingsboard()
pg = _connect_postgres(readonly=True)
records, skipped = plan_thingsboard_repairs(
    json.loads(Path("/input/parity.json").read_text()), pg, tb
)
report = read_repair_value_report(tb, records, skipped_nested_fields=len(skipped))
print(json.dumps(report, indent=2))
assert not report["conflicts"]

assert report["existingEqualValues"] == report["values"], "Missing restored values"
