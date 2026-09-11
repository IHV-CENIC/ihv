import json
from pathlib import Path
from datetime import datetime, timezone
from chirpstack_api.api import device_profile_pb2
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager

c = ChirpStackDeviceManager(load_settings(Path(".env")))
identifier = "83e14a2c-0104-4308-b5d0-b11cb9a41858"
profile = c.call_rpc(
    c.profiles.Get, device_profile_pb2.GetDeviceProfileRequest(id=identifier)
).device_profile
assert profile.device_status_req_interval == 0
assigned = c.assigned_devices(identifier)
assert len(assigned) == 4 and {x["dev_eui"] for x in assigned} == {
    "a84041d7245dcd90",
    "a840418ea85dcd91",
    "a840417c755dd3cf",
    "a84041d8ec5dcd94",
}
profile.device_status_req_interval = 1
c.call_rpc(
    c.profiles.Update, device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile)
)
assert (
    c.call_rpc(
        c.profiles.Get, device_profile_pb2.GetDeviceProfileRequest(id=identifier)
    ).device_profile
    == profile
)
Path("tmp/task-packet-permanent/quad-status-restored.json").write_text(
    json.dumps(
        {
            "at": datetime.now(timezone.utc).isoformat(),
            "profile_id": identifier,
            "device_status_req_interval": 1,
            "full_readback_matches": True,
        },
        indent=2,
    )
    + "\n"
)
print("Normal daily status polling restored on four quads; readback verified")
