import json
import hashlib
from pathlib import Path

root = Path("tmp/task-rf-attribution")
p = json.loads(
    Path(
        "tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-attribution.json"
    ).read_text()
)
r = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
names = {d["name"] for d in r["devices"] if d["assessment"] == "likely RF loss"}
assert len(names) == 12
candidate = [d for d in p["native_comparison"]["devices"] if d["name"] in names]
assert sum(d["thingsboard_missing"] for d in candidate) == 1141
assert sum(len(d["missing_found_gateway"]) for d in candidate) == 1
assert all(
    not d["missing_found_native"] and not d["missing_found_application"] for d in candidate
)
assert not p["continuity"]["native_records_without_gateway_match_within_60s"]
assert p["continuity"]["native_records"] == 22870
assert not p["watchdog"]["relevant_failures"]
assert p["atmos_persistence_check"]["present_keys"] == []
for name, digest in p["source_sha256"].items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
text = Path("sensors/chirpstack/sensor-rf-summary-2026-09-09.md").read_text()
assert "166 / 862" in text and "19.26%" in text
print(
    (
        "PASS: source hashes, 12-device scope, 1141 gaps, one gateway exception, 22870 pos"
        "itive controls, watchdog checks, ATMOS persistence, corrected report rate"
    )
)
