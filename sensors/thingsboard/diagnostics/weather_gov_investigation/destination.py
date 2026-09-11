import json
import subprocess
import base64
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_device_queries import fetch_device_infos
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_transport import session_request

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
secret = json.loads(
    subprocess.check_output(
        [
            "kubectl",
            "-n",
            "ihv-cenic",
            "get",
            "secret",
            "ihv-weather-gov-reference",
            "-o",
            "json",
        ]
    )
)
token = base64.b64decode(secret["data"]["thingsboard-device-token"]).decode()
for d in fetch_device_infos(s, page_size=100):
    id = entity_id_from_item(d)
    c = session_request(s, path=f"/api/device/{id}/credentials", method="GET")
    if c.get("credentialsId") == token:
        print("Upload token matches:", d["name"], id)
        print("Device profile:", d.get("deviceProfileId"))
        break
else:
    print("NO MATCH in tenant devices")
