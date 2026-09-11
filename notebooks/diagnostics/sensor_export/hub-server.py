import json
import os
import time
import requests
from jupyterhub import orm

username = "ordingj@sonoma.edu"
action = os.environ.get("SENSOR_HUB_ACTION", "status")
session_factory = orm.new_session_factory("sqlite:////srv/jupyterhub/jupyterhub.sqlite")
db = session_factory()
user = orm.User.find(db, username)
assert user is not None and user.admin
api_token = orm.APIToken.new(
    user=user, note="Temporary sensor notebook verification", expires_in=600
)
# A deleted token row ID can remain cached in the running Hub session.
# Give this short-lived verification token a fresh row identity.
row = orm.APIToken.find(db, api_token)
assert row is not None
row.id = max(row.id, int(time.time()))
db.commit()
try:
    headers = {"Authorization": "token " + api_token}
    url = "http://127.0.0.1:8081/hub/api/users/" + requests.utils.quote(username, safe="")
    response = requests.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    state = response.json()
    if action == "start":
        assert not state.get("servers"), "A user server already exists"
        response = requests.post(
            url + "/server", headers=headers, json={"profile": "sensor-data"}, timeout=30
        )
        response.raise_for_status()
        print(json.dumps({"action": "start", "status": response.status_code}))
    else:
        print(
            json.dumps(
                {
                    "servers": {
                        name: {
                            k: server.get(k)
                            for k in ["ready", "pending", "url", "user_options"]
                        }
                        for name, server in state.get("servers", {}).items()
                    }
                }
            )
        )
finally:
    row = orm.APIToken.find(db, api_token)
    if row is not None:
        db.delete(row)
        db.commit()
    db.close()
