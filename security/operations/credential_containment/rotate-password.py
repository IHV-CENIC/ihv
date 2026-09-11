"""Rotate the exposed administrator password and verify session invalidation."""

import json
import os
import secrets
import time
import urllib.error
import yaml
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
    fetch_current_user,
)
from sensors.thingsboard.thingsboard_transport import api_request

root = Path("tmp/task-credential-containment")
inventory = json.loads((root / "consumer-partial.json").read_text())
assert not inventory["password_references"], (
    "Managed password consumers require synchronized updates"
)
p = THINGSBOARD_CREDENTIALS_PATH
before = p.read_text()
cfg = yaml.safe_load(before)
auth = cfg["thingsboard"]["auth"]
old = auth["password"]
s = load_authenticated_session(p)


def request(path, *, headers=None, payload=None):
    return api_request(
        base_url=s.base_url,
        path=path,
        method="POST" if payload is not None else "GET",
        headers=headers or {},
        ssl_context=s.ssl_context,
        payload=payload,
        timeout_seconds=30,
    )


prior = request("/api/auth/login", payload={"username": auth["username"], "password": old})
replacement = "Ihv!" + secrets.token_urlsafe(36)
secret = root / "replacement-password.secret"
fd = os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(replacement)
auth["password"] = replacement
candidate = p.with_name(p.name + ".rotation")
fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
# JWT invalidation compares issue times at second resolution.
time.sleep(2)
request(
    "/api/auth/changePassword",
    headers=s.headers,
    payload={"currentPassword": old, "newPassword": replacement},
)
os.replace(candidate, p)
assert fetch_current_user(load_authenticated_session(p))["authority"] == "TENANT_ADMIN"
result = {
    "password_changed": True,
    "local_credentials_updated": True,
    "new_password_login_passed": True,
    "configuration_mode": oct(p.stat().st_mode & 0o777),
}
for name, path, headers, payload in [
    ("old_password", "/api/auth/login", {}, {"username": auth["username"], "password": old}),
    (
        "old_access_token",
        "/api/auth/user",
        {"X-Authorization": "Bearer " + prior["token"]},
        None,
    ),
    ("old_refresh_token", "/api/auth/token", {}, {"refreshToken": prior["refreshToken"]}),
]:
    try:
        request(path, headers=headers, payload=payload)
    except urllib.error.HTTPError as e:
        result[name + "_http_status"] = e.code
        assert e.code == 401, f"{name} returned unexpected status"
    else:
        raise SystemExit(name + " remains accepted; investigate invalidation")
key = (root / "replacement-key.secret").read_text()
assert (
    request("/api/auth/user", headers={"X-Authorization": "ApiKey " + key})["authority"]
    == "TENANT_ADMIN"
)
result["replacement_api_key_still_valid"] = True
(root / "password-result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
