"""Choose the deployment window and write shared packet-progress evidence."""

from pathlib import Path
from datetime import datetime, timezone
from sensors.diagnostics.packet_progress_readback import write_packet_progress
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot

r = Path("tmp/task-packet-defects")
snap = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, 100)
start = int((r / "quad-profile-applied.json").stat().st_mtime * 1000)
end = int(datetime.now(timezone.utc).timestamp() * 1000)
write_packet_progress(
    snap,
    start_ts=start,
    end_ts=end,
    profile_path=r / "tb-profile-before.json",
    report_path=r / "live-progress.json",
)
