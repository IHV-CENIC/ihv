import json
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import session_request

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)


def get(p):
    return session_request(s, path=p, method="GET")


p = get("/api/deviceProfile/de1ac860-af5a-11f0-9290-07ec1ba25b56")
print("Profile", p.get("name"), "defaultRuleChainId", p.get("defaultRuleChainId"))
rs = get("/api/ruleChains?pageSize=100&page=0&type=CORE")["data"]
for r in rs:
    print("Chain", r["name"], r["id"], r.get("root"))
    if r.get("root") or r["id"] == p.get("defaultRuleChainId"):
        m = get("/api/ruleChain/" + r["id"]["id"] + "/metadata")
        print(json.dumps(m, indent=2))
