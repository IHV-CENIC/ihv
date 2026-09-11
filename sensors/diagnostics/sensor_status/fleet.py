from pathlib import Path
from datetime import datetime, timezone
import json
from sensors.chirpstack.client import load_settings, ChirpStackDeviceProfileClient

client = ChirpStackDeviceProfileClient(load_settings(Path(".env")))
profiles = {}
rows = []
try:
    for app, device in client.application_device_items():
        if device.device_profile_id not in profiles:
            profile = client.get_profile(device.device_profile_id)
            profiles[device.device_profile_id] = getattr(profile, "uplink_interval", None)
        rows.append(
            {
                "application": app.name,
                "name": device.name,
                "dev_eui": device.dev_eui,
                "last_seen": device.last_seen_at.ToDatetime(tzinfo=timezone.utc).isoformat()
                if device.HasField("last_seen_at")
                else None,
                "uplink_interval_seconds": profiles[device.device_profile_id],
            }
        )
finally:
    client.channel.close()
report = {"checked_at": datetime.now(timezone.utc).isoformat(), "devices": rows}
Path("tmp/task-sensor-status/fleet.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
