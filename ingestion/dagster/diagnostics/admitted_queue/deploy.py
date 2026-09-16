"""Deploy the verified report-admission image while preserving live instance settings."""

from pathlib import Path
import json
import subprocess
import yaml

root = Path("tmp/task-admitted-queue")
image = root.joinpath("release-image.txt").read_text().strip()


def k(*args):
    return subprocess.check_output(["kubectl", "-n", "ihv-cenic", *args], text=True)


cm = json.loads(k("get", "configmap", "map-dagster-instance-object-v1", "-o", "json"))
root.joinpath("instance-before.json").write_text(json.dumps(cm, indent=2))
settings = yaml.safe_load(cm["data"]["dagster.yaml"])
assert settings["run_coordinator"]["class"] == "MediaReportRunCoordinator"
settings["run_launcher"]["config"]["job_image"] = image
patch = {"data": {"dagster.yaml": yaml.safe_dump(settings, sort_keys=False)}}
root.joinpath("instance-patch.json").write_text(json.dumps(patch))
print(k("scale", "deployment/map-dagster-daemon", "--replicas=0"), flush=True)
print(k("rollout", "status", "deployment/map-dagster-daemon", "--timeout=60s"), flush=True)
print(
    k(
        "patch",
        "configmap",
        "map-dagster-instance-object-v1",
        "--type=merge",
        "--patch-file",
        str(root / "instance-patch.json"),
    ),
    flush=True,
)
print(k("set", "image", "deployment/map-dagster-webserver", "webserver=" + image), flush=True)
print(k("rollout", "status", "deployment/map-dagster-webserver", "--timeout=300s"), flush=True)
print(k("set", "image", "deployment/map-dagster-daemon", "daemon=" + image), flush=True)
print(k("scale", "deployment/map-dagster-daemon", "--replicas=1"), flush=True)
print(k("rollout", "status", "deployment/map-dagster-daemon", "--timeout=300s"), flush=True)
