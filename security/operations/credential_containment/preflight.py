"""Read credential-free ThingsBoard identity and API route metadata."""

import json
from pathlib import Path
import urllib.request
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
    fetch_current_user,
)

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
u = fetch_current_user(s)
result = {
    "authority": u.get("authority"),
    "user_id": u.get("id", {}).get("id"),
    "base_url": s.base_url,
    "auth_mode": s.auth_mode,
}
try:
    request = urllib.request.Request(s.base_url + "/v3/api-docs", headers=s.headers)
    with urllib.request.urlopen(request, context=s.ssl_context, timeout=30) as response:
        spec = json.load(response)
    paths = {
        p: v
        for p, v in spec.get("paths", {}).items()
        if any(x in p.lower() for x in ["apikey", "session", "logout", "password"])
    }
    Path("tmp/task-credential-containment/api-routes.json").write_text(
        json.dumps(paths, indent=2)
    )
    result["security_routes"] = list(paths)
except Exception as e:
    result["api_schema_error_type"] = type(e).__name__
Path("tmp/task-credential-containment/preflight.json").write_text(
    json.dumps(result, indent=2) + "\n"
)
print(json.dumps(result, indent=2))
