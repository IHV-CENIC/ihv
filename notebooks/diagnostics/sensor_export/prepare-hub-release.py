from pathlib import Path
import json
import re
import yaml

root = Path("tmp/task-sensor-export")
text = (root / "hub-build-exports.sh").read_text()
images = re.findall(
    r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-sensor-jupyterhub@sha256:[0-9a-f]{64}",
    text,
)
assert images, "No verified image digest"
image = images[-1]
p = Path("notebooks/k8s/config.yaml")
s = p.read_text()
s = re.sub(
    r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-sensor-jupyterhub(?::[^\s]+|@sha256:[0-9a-f]{64})",
    image,
    s,
)
p.write_text(s)
profile = next(
    p for p in yaml.safe_load(s)["singleuser"]["profileList"] if p.get("slug") == "sensor-data"
)
live = json.loads((root / "hub-values-pre-upgrade.json").read_text())
profiles = live["singleuser"]["profileList"]
assert not any(p.get("slug") == "sensor-data" for p in profiles)
profiles.append(profile)
(root / "hub-release-values.yaml").write_text(
    yaml.safe_dump({"singleuser": {"profileList": profiles}}, sort_keys=False)
)
(root / "hub-release-image.txt").write_text(image + "\n")
print(image)
