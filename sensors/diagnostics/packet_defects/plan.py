import json
from pathlib import Path
from google.protobuf.json_format import MessageToDict
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import session_request

root = Path("tmp/task-packet-defects")
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
profiles = json.loads((root / "device-profiles.json").read_text())["data"]
info = next(p for p in profiles if p["name"] == "default")
p = session_request(s, path="/api/deviceProfile/" + info["id"]["id"], method="GET")
assert p.get("defaultQueueName") in (None, "Main")
(root / "tb-profile-before.json").write_text(json.dumps(p, indent=2) + "\n")
after = dict(p)
after["defaultQueueName"] = "HighPriority"
(root / "tb-profile-after.json").write_text(json.dumps(after, indent=2) + "\n")
c = ChirpStackDeviceManager(load_settings(Path(".env")))
devices = [
    (app, d) for app, d in c.application_device_items() if d.name.startswith("SE0X-LS-")
]
assert {d.name for _, d in devices} == {"SE0X-LS-1", "SE0X-LS-2", "SE0X-LS-3", "SE0X-LS-4"}
ids = {c.get_device(d.dev_eui).device_profile_id for _, d in devices}
assert len(ids) == 1
pid = next(iter(ids))
resp = c.call_rpc(
    c.profiles.Get,
    __import__(
        "chirpstack_api.api.device_profile_pb2", fromlist=["GetDeviceProfileRequest"]
    ).GetDeviceProfileRequest(id=pid),
)
before = MessageToDict(resp.device_profile, preserving_proto_field_name=True)
assert before["device_status_req_interval"] == 1
(root / "quad-profile-before.json").write_text(json.dumps(before, indent=2) + "\n")
after = dict(before)
after["device_status_req_interval"] = 0
(root / "quad-profile-after.json").write_text(json.dumps(after, indent=2) + "\n")
assigned = c.assigned_devices(pid)
assert len(assigned) == 4
print("quad assignment", assigned)
(root / "profile-change-plan.json").write_text(
    json.dumps(
        {
            "thingsboard": {
                "id": p["id"]["id"],
                "name": p["name"],
                "change": {
                    "defaultQueueName": {
                        "before": p.get("defaultQueueName"),
                        "after": "HighPriority",
                    }
                },
            },
            "chirpstack": {
                "id": pid,
                "name": before["name"],
                "assigned_devices": assigned,
                "change": {"device_status_req_interval": {"before": 1, "after": 0}},
            },
        },
        indent=2,
    )
    + "\n"
)
print("Plans saved. No writes applied.")
