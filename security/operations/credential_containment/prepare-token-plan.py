"""Freeze current credentials and managed consumer references for rotation."""

import json
import os
import secrets
import concurrent.futures
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import api_request

root = Path("tmp/task-credential-containment")
inventory = json.loads((root / "consumer-inventory.json").read_text())
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)


def prepare(pair):
    identifier, d = pair
    if not d["references"]:
        return None
    c = api_request(
        base_url=s.base_url,
        path=f"/api/device/{identifier}/credentials",
        method="GET",
        headers=s.headers,
        ssl_context=s.ssl_context,
        timeout_seconds=30,
    )
    assert c["credentialsType"] == "ACCESS_TOKEN"
    return {
        "device_id": identifier,
        "name": d["name"],
        "references": d["references"],
        "before": c,
        "new_token": secrets.token_urlsafe(32),
    }


with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    rows = [x for x in pool.map(prepare, inventory["devices"].items()) if x]
assert len(rows) == 28
plan = {
    "origin": s.base_url,
    "api_key": (root / "replacement-key.secret").read_text(),
    "devices": rows,
}
p = root / "device-token-plan.secret.json"
fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(plan, f)
print("Prepared", len(rows), "device replacements; secret plan mode 0600")
