from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot

s = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, page_size=100)
for d in s.device_infos:
    print(d["name"])
