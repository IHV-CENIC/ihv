import json
from datetime import datetime, timezone
from pathlib import Path

from sensors.diagnostics.packet_defects.telemetry_comparison import (
    mismatched_telemetry_keys,
)
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows

root = Path("tmp/task-packet-defects")
audit = json.loads((root / "atmos-recovery-result.json").read_text())
expected = audit["expected"]
ts = audit["timestamp_ms"]
keys = audit["keys_checked"]
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
after = fetch_timeseries_rows(
    s, device_id=audit["device_id"], keys=keys, start_ts=ts - 1, end_ts=ts + 1, limit=10
)


missing = mismatched_telemetry_keys(after, expected, ts)
audit.update(
    after=after,
    missing_or_mismatched=missing,
    verified_at=datetime.now(timezone.utc).isoformat(),
    verification_window_ms=[ts - 1, ts + 1],
    preflight_limitation=(
        "Original zero-width query was invalid; counter absence was established by the ear"
        "lier broad-window comparison, but all-key absence was not proven before replay."
    ),
)
(root / "atmos-recovery-result.json").write_text(json.dumps(audit, indent=2) + "\n")
assert not missing, missing
print("Recovered frame 133150; verified", len(expected), "stored values at original timestamp")
