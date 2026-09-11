import json
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
    fetch_current_user,
)
from sensors.thingsboard.thingsboard_transport import api_request

session = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
user = fetch_current_user(session)


def get(path):
    return api_request(
        base_url=session.base_url,
        path=path,
        method="GET",
        headers=session.headers,
        ssl_context=session.ssl_context,
        timeout_seconds=30,
    )


devices = get("/api/tenant/devices?pageSize=100&page=0")
dashboards = get("/api/tenant/dashboards?pageSize=100&page=0")
out = {
    "authenticated": True,
    "authority": user["authority"],
    "devices": devices["totalElements"],
    "dashboards": dashboards["totalElements"],
}
assert out["authority"] == "TENANT_ADMIN" and out["devices"] == 29 and out["dashboards"] > 0
Path("tmp/task-credential-containment/assurance/admin.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
print(json.dumps(out))
