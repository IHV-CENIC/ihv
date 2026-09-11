import json
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import session_request

s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
for name, path in [
    ("queues", "/api/queues?serviceType=TB-RULE-ENGINE&pageSize=100&page=0"),
    ("rule-chains", "/api/ruleChains?pageSize=100&page=0"),
]:
    p = session_request(s, path=path, method="GET")
    Path("tmp/task-packet-defects/" + name + ".json").write_text(
        json.dumps(p, indent=2) + "\n"
    )
    print(name, json.dumps(p)[:3500])
