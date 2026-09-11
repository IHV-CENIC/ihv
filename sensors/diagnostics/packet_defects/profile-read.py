import json
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import session_request

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
p = session_request(s, path="/api/deviceProfiles?pageSize=100&page=0", method="GET")
Path("tmp/task-packet-defects/device-profiles.json").write_text(json.dumps(p, indent=2) + "\n")
for d in p["data"]:
    print(d["name"], d["id"]["id"], d.get("defaultQueueName"), d.get("default"))
