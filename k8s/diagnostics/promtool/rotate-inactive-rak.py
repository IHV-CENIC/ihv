"""Replace the undeployed RAK credential without changing producer configuration."""

import json
import os
import secrets
import urllib.error
import urllib.request
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import api_request

root = Path("tmp/task-promtool")
inventory = json.loads(
    Path("tmp/task-credential-containment/consumer-inventory.json").read_text()
)
identifier = next(
    k
    for k, v in inventory["devices"].items()
    if v["name"] == "RAK12027 WisBlock Seismic Sensor"
)
assert not inventory["devices"][identifier]["references"]
session = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)


def api(path, body=None):
    return api_request(
        base_url=session.base_url,
        path=path,
        method="POST" if body is not None else "GET",
        headers=session.headers,
        ssl_context=session.ssl_context,
        payload=body,
        timeout_seconds=30,
    )


device = api("/api/device/" + identifier)
assert device["name"] == "RAK12027 WisBlock Seismic Sensor"
credential = api("/api/device/" + identifier + "/credentials")
assert credential["credentialsType"] == "ACCESS_TOKEN"
old = credential["credentialsId"]
new = secrets.token_urlsafe(32)
fd = os.open(root / "rak-token-plan.secret.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump({"device_id": identifier, "before": credential, "replacement": new}, f)
credential["credentialsId"] = new
api("/api/device/credentials", credential)
assert api("/api/device/" + identifier + "/credentials")["credentialsId"] == new
result = {
    "device_id": identifier,
    "status": "inactive",
    "deployment": "pending",
    "owner_confirmed_not_deployed": True,
    "producer_configuration_changes": 0,
}
for label, token in [("old", old), ("new", new)]:
    request = urllib.request.Request(session.base_url + "/api/v1/" + token + "/attributes")
    try:
        with urllib.request.urlopen(
            request, context=session.ssl_context, timeout=30
        ) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    result[label + "_token_http_status"] = status
assert result["old_token_http_status"] == 401 and result["new_token_http_status"] == 200
(root / "rak-result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result))
