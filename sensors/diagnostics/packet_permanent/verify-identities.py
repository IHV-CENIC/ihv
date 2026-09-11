from pathlib import Path
import json
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.local_archive.thingsboard_verification import _device_id
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
key = Path("tmp/task-packet-permanent/verification-key.secret").read_text()
c = ChirpStackDeviceManager(load_settings(Path(".env")))
out = []
for app, d in c.application_device_items():
    dev = c.get_device(d.dev_eui)
    token = dev.variables.get("ThingsBoardAccessToken")
    if not token:
        continue
    try:
        identifier = _device_id(
            s.base_url, d.name, token, key, dev.variables.get("ThingsBoardDeviceId", "")
        )
        out.append(
            {"dev_eui": d.dev_eui, "name": d.name, "device_id": identifier, "matched": True}
        )
    except Exception as e:
        out.append(
            {
                "dev_eui": d.dev_eui,
                "name": d.name,
                "matched": False,
                "error_type": type(e).__name__,
            }
        )
    print(out[-1], flush=True)
Path("tmp/task-packet-permanent/device-identities.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
