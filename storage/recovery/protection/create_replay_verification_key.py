"""Create the ThingsBoard API key that the archive replay worker uses to verify stored values.

Run ``python -m storage.recovery.protection.create_replay_verification_key`` from the
repository root. It signs in with the ThingsBoard credentials file and creates a key with no
expiry for that user. The secret goes owner-only to
``tmp/task-packet-permanent/verification-key.secret``, and the key metadata goes to
``verification-key-metadata.json`` beside it. The command stops when a local secret already
exists. The credential containment commands in ``security/operations/credential_containment``
read the same secret file.
"""

import json
import os
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
    fetch_current_user,
)
from sensors.thingsboard.thingsboard_transport import session_request

p = Path("tmp/task-packet-permanent/verification-key.secret")
if p.exists():
    raise SystemExit("Existing local key retained")
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
u = fetch_current_user(s)
result = session_request(
    s,
    path="/api/apiKey",
    method="POST",
    payload={
        "userId": u["id"],
        "description": "IHV archive telemetry storage verification",
        "expirationTime": 0,
        "enabled": True,
    },
)
value = result.pop("value")
value = value.removeprefix("ApiKey ")
fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(value)
Path("tmp/task-packet-permanent/verification-key-metadata.json").write_text(
    json.dumps(result, indent=2) + "\n"
)
print("Dedicated verification credential created; secret saved owner-only")
