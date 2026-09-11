import argparse
import json
import copy
from pathlib import Path
from google.protobuf.json_format import ParseDict, MessageToDict
from chirpstack_api.api import device_profile_pb2
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import session_request

root = Path("tmp/task-packet-defects")
parser = argparse.ArgumentParser()
parser.add_argument("target", choices=["tb", "quad"])
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
before = json.loads((root / f"{args.target}-profile-before.json").read_text())
after = json.loads((root / f"{args.target}-profile-after.json").read_text())
key = "defaultQueueName" if args.target == "tb" else "device_status_req_interval"
assert {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)} == {key}
if args.target == "tb":
    s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
    path = "/api/deviceProfile/" + before["id"]["id"]
    current = session_request(s, path=path, method="GET")
    assert current == before, "Concurrent profile change"
    queue = session_request(s, path="/api/queues/name/HighPriority", method="GET")
    strategy = queue["processingStrategy"]
    assert (
        strategy["type"] == "RETRY_FAILED_AND_TIMED_OUT"
        and strategy["retries"] == 0
        and strategy["failurePercentage"] == 0
    )
    if args.apply:
        result = session_request(s, path="/api/deviceProfile", method="POST", payload=after)
        verified = session_request(s, path=path, method="GET")
        expected = copy.deepcopy(after)
        actual = copy.deepcopy(verified)
        expected.pop("version", None)
        actual.pop("version", None)
        assert expected == actual, "Profile readback differs"
else:
    c = ChirpStackDeviceManager(load_settings(Path(".env")))
    original = ParseDict(before, device_profile_pb2.DeviceProfile())
    expected = ParseDict(after, device_profile_pb2.DeviceProfile())
    current = c.call_rpc(
        c.profiles.Get, device_profile_pb2.GetDeviceProfileRequest(id=original.id)
    ).device_profile
    assert current == original, "Concurrent profile change"
    assignments = c.assigned_devices(original.id)
    planned = json.loads((root / "profile-change-plan.json").read_text())["chirpstack"][
        "assigned_devices"
    ]
    assert len(assignments) == 4 and {d["dev_eui"] for d in assignments} == {
        d["dev_eui"] for d in planned
    }
    if args.apply:
        c.call_rpc(
            c.profiles.Update,
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=expected),
        )
        verified_pb = c.call_rpc(
            c.profiles.Get, device_profile_pb2.GetDeviceProfileRequest(id=original.id)
        ).device_profile
        assert verified_pb == expected, "Profile readback differs"
        verified = MessageToDict(verified_pb, preserving_proto_field_name=True)
if args.apply:
    (root / f"{args.target}-profile-applied.json").write_text(
        json.dumps(verified, indent=2) + "\n"
    )
    print(args.target, "applied and exact readback passed")
else:
    print(args.target, "preflight passed; no writes")
