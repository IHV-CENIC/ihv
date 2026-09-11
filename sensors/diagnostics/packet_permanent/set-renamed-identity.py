from pathlib import Path
from google.protobuf.json_format import MessageToDict
from chirpstack_api.api import device_pb2
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.local_archive.thingsboard_verification import _device_id
import json

c = ChirpStackDeviceManager(load_settings(Path(".env")))
dev = c.get_device("a8404117585fd05d")
before = MessageToDict(dev, preserving_proto_field_name=True)
key = Path("tmp/task-packet-permanent/verification-key.secret").read_text()
identifier = "4fdaf9f0-5ad9-11f1-8f07-39f8212df08f"
assert (
    _device_id(
        "http://thingsboard.nrp-nautilus.io:8080",
        dev.name,
        dev.variables["ThingsBoardAccessToken"],
        key,
        identifier,
    )
    == identifier
)
assert (
    not dev.variables.get("ThingsBoardDeviceId")
    or dev.variables["ThingsBoardDeviceId"] == identifier
)
dev.variables["ThingsBoardDeviceId"] = identifier
c.call_rpc(c.devices.Update, device_pb2.UpdateDeviceRequest(device=dev))
assert c.get_device(dev.dev_eui) == dev
Path("tmp/task-packet-permanent/renamed-identity-applied.json").write_text(
    json.dumps(
        {
            "dev_eui": dev.dev_eui,
            "name": dev.name,
            "changed_field": "variables.ThingsBoardDeviceId",
            "value": identifier,
            "full_device_readback_matches": True,
        },
        indent=2,
    )
    + "\n"
)
print("Renamed device stable identity applied; token and full device readback verified")
