import argparse
import json
import subprocess
import math
import time
from pathlib import Path
from datetime import datetime, timezone
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_telemetry_snapshot_reads import fetch_timeseries_keys
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from sensors.thingsboard.thingsboard_rule_chain_scripts import (
    load_rule_chain_script,
    run_update_script_test,
)

root = Path("tmp/task-packet-defects")
parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
device = "a4302a80-afca-11f0-b774-495d95d2e440"
plan = json.loads((root / "atmos-replay-plan.json").read_text())
packet = plan["telemetry"][0]
ts = packet["ts"]
expected = run_update_script_test(
    s,
    script=load_rule_chain_script("atmos41-normalizer"),
    message=packet["values"],
    metadata={"deviceName": "SDI-12-LS-US915-3"},
)["msg"]
expected = {k: v for k, v in expected.items() if v is not None}
keys = sorted(set(fetch_timeseries_keys(s, device_id=device)) | set(expected))


def read():
    return fetch_timeseries_rows(
        s, device_id=device, keys=keys, start_ts=ts - 1, end_ts=ts + 1, limit=10
    )


before = read()
assert not any(before.values()), "Existing values found; refuse replay"
audit = {
    "device_id": device,
    "counter": 133150,
    "timestamp_ms": ts,
    "checked_at": datetime.now(timezone.utc).isoformat(),
    "keys_checked": keys,
    "before": before,
    "expected": expected,
}
(root / "atmos-recovery-preflight.json").write_text(json.dumps(audit, indent=2) + "\n")
if not args.apply:
    print("No existing values; expected", len(expected), "keys; no replay")
    raise SystemExit
remote = (
    "export PATH=/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resour"
    "ces/bin:/usr/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-comp"
    "ose.yml -f docker-compose.local-archive.yml exec -T chirpstack-local-replay python - "
    "--apply"
)
r = subprocess.run(
    [
        "ssh",
        "-i",
        "/Users/josephording/.ssh/id_ed25519_ihv_backup",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "ihv@ihv-mac-studio",
        remote,
    ],
    input=(root / "remote-replay-atmos.py").read_text(),
    text=True,
    capture_output=True,
    check=True,
)
audit["delivery"] = json.loads(r.stdout)
assert audit["delivery"]["counter"] == 133150 and audit["delivery"]["timestamp_ms"] == ts
(root / "atmos-recovery-result.json").write_text(json.dumps(audit, indent=2) + "\n")


def equal(actual, want):
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try:
            return math.isclose(float(actual), want, rel_tol=1e-9, abs_tol=1e-9)
        except (ValueError, TypeError):
            return False
    return str(actual) == str(want)


for attempt in range(12):
    after = read()
    missing = [
        k
        for k, v in expected.items()
        if not any(
            row.get("ts") == ts and equal(row.get("value"), v) for row in after.get(k, [])
        )
    ]
    if not missing:
        break
    time.sleep(3)
audit.update(
    after=after,
    missing_or_mismatched=missing,
    verified_at=datetime.now(timezone.utc).isoformat(),
)
(root / "atmos-recovery-result.json").write_text(json.dumps(audit, indent=2) + "\n")
assert not missing, missing
print("Recovered frame 133150; verified", len(expected), "stored values at original timestamp")
