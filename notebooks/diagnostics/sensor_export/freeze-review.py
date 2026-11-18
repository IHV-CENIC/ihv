from pathlib import Path
import difflib
import hashlib
import json

root = Path("tmp/task-sensor-export")
paths = [
    "sensors/influxdb/sensor_export.py",
    "sensors/influxdb/generate_sensor_notebooks.py",
    "notebooks/sensor-notebooks/influx-sensor-export.ipynb",
    "tests/test_sensor_export.py",
    "tests/sensors/test_sensor_notebook_runtime.py",
    "notebooks/sensor-notebooks/README.md",
    "requirements-dev.txt",
    "TODO.md",
    "CHANGELOG.md",
    "notebooks/images/Dockerfile.sensor-jupyterhub",
    "notebooks/images/start-sensor-notebook.sh",
    "notebooks/images/sensor-image-sources.list",
    "notebooks/k8s/config.yaml",
    "notebooks/README.md",
    "k8s/images/build_runtime_image_in_k8s.sh",
    "tests/sensors/test_sensor_notebook_image.py",
    "tests/test_yolo_jupyterhub_profile.py",
]
patch = ""
for p in paths:
    before = (
        root
        / (
            "hub-baseline"
            if p.startswith("notebooks/")
            or p
            in [
                "k8s/images/build_runtime_image_in_k8s.sh",
                "tests/test_yolo_jupyterhub_profile.py",
            ]
            else "baseline"
        )
        / Path(p).name
    )
    patch += "".join(
        difflib.unified_diff(
            before.read_text().splitlines(True) if before.exists() else [],
            Path(p).read_text().splitlines(True),
            fromfile="a/" + p,
            tofile="b/" + p,
        )
    )
root.joinpath("review.patch").write_text(patch)
standards = (
    Path("/Users/josephording/.agents/skills/code-review/SKILL.md")
    .read_text()
    .split("### 3. Identify the standards sources", 1)[1]
    .split("### 4.", 1)[0]
)
packet = {
    "selection": (
        "Immutable baseline copied before this slice. New files are additions. Excludes pr"
        "evious Studio/queue work and pre-existing TODO deletion."
    ),
    "sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "patch": patch,
    "files": paths,
    "standards": standards,
    "intent": (
        "create jupyter notebook for exporting sensor data; support filtering by date rang"
        "e, sensor type, block, etc.; support CSV, JSON, and Excel; pull from public-reada"
        "ble source so this can be run without needing authentication."
    ),
    "user_steering": (
        "Run the notebook in the JupyterHub deployment and confirm an image is ready to us"
        "e with it."
    ),
    "policy": (
        "Reuse existing public defaults, preserve raw measurements, preserve existing note"
        "books, no private environment credentials. Short clear docs, no em dashes. Ignore"
        " tooling-enforced style checks."
    ),
}
root.joinpath("review-packet.json").write_text(json.dumps(packet, indent=2))
