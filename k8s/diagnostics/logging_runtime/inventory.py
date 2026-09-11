from pathlib import Path
import subprocess
import yaml

names = {"k8s-failure-logging-scripts", "ihv-prometheus-alert-email-scripts"}
paths = (
    subprocess.check_output(
        [
            "rg",
            "-l",
            "name: (k8s-failure-logging-scripts|ihv-prometheus-alert-email-scripts)",
            "--glob",
            "*.yaml",
        ]
    )
    .decode()
    .splitlines()
)
for name in paths:
    if name.endswith(".configmap.yaml"):
        continue
    for d in yaml.safe_load_all(Path(name).read_text()):
        if not d:
            continue

        def walk(obj):
            if isinstance(obj, dict):
                if "volumes" in obj:
                    target = [
                        v["name"]
                        for v in obj["volumes"]
                        if v.get("configMap", {}).get("name") in names
                    ]
                    if target:
                        print(
                            name,
                            d.get("kind"),
                            target,
                            "init",
                            len(obj.get("initContainers", [])),
                        )
                for v in obj.values():
                    walk(v)
            if isinstance(obj, list):
                for v in obj:
                    walk(v)

        walk(d)
