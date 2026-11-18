from pathlib import Path
import json
import yaml
import copy
import subprocess

base = Path("tmp/task-logging-runtime")
cms = {"k8s-failure-logging-scripts", "ihv-prometheus-alert-email-scripts"}
owners = {}
for f in (base / "owned-manifests.txt").read_text().splitlines():
    for d in yaml.safe_load_all(Path(f).read_text()):
        if d and d.get("kind") == "CronJob":
            owners[(d["metadata"].get("namespace", "ihv-cenic"), d["metadata"]["name"])] = d[
                "spec"
            ]["jobTemplate"]["spec"]["template"]["spec"]
owners[("ihv-cenic", "ihv-sort-unsorted-nightly")] = yaml.safe_load(
    Path("ingestion/sorter/ihv-sort-unsorted-nightly.logging.patch.yaml").read_text()
)["spec"]["jobTemplate"]["spec"]["template"]["spec"]
patches = []
seen = set()
for filename in ("ihv-live.json", "thingsboard-live.json"):
    for w in json.loads((base / filename).read_text())["items"]:
        ns = w["metadata"]["namespace"]
        name = w["metadata"]["name"]
        pod = w["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        refs = [v for v in pod.get("volumes", []) if v.get("configMap", {}).get("name") in cms]
        if not refs:
            continue
        assert (ns, name) in owners, (ns, name)
        owned = owners[(ns, name)]
        init = owned["initContainers"][0]
        assert init["name"] == "install-runtime-scripts"
        updated = copy.deepcopy(pod)
        for v in updated["volumes"]:
            if v in refs:
                v.pop("configMap")
                v["emptyDir"] = {}
        updated["initContainers"] = [copy.deepcopy(init)] + updated.get("initContainers", [])
        patch = [
            {
                "op": "test",
                "path": "/metadata/resourceVersion",
                "value": w["metadata"]["resourceVersion"],
            },
            {
                "op": "replace",
                "path": "/spec/jobTemplate/spec/template/spec/volumes",
                "value": updated["volumes"],
            },
            {
                "op": "add",
                "path": "/spec/jobTemplate/spec/template/spec/initContainers",
                "value": updated["initContainers"],
            },
        ]
        (base / f"patch-{ns}-{name}.json").write_text(json.dumps(patch))
        patches.append([ns, name])
        for c in updated["containers"]:
            key = c["image"]
            if key in seen:
                continue
            seen.add(key)
            c = copy.deepcopy(c)
            mounts = [
                m for m in c.get("volumeMounts", []) if m["name"] in {v["name"] for v in refs}
            ]
            assert mounts, name
            # Read image-supplied files; do not invoke workloads or delivery functions.
            c["command"] = ["/bin/sh", "-ec"]
            c["args"] = [
                "set -eu\n"
                + "".join(
                    f"test -r {m[('mountPath')]}/send_k8s_failure_alert.py\nsha256sum {
                        m[('mountPath')]
                    }/send_k8s_failure_alert.py\n"
                    for m in mounts
                )
                + (
                    'if command -v python3 >/dev/null; then python3 -c "import k8s.failu'
                    "re_logging.send_k8s_failure_alert; import k8s.failure_logging.run_w"
                    "ith_python_failure_logging; print('imports passed')\"; fi"
                )
            ]
            c["volumeMounts"] = mounts
            c.pop("envFrom", None)
            c["env"] = [
                {
                    "name": "PYTHONPATH",
                    "value": ":".join(str(Path(m["mountPath"]).parent) for m in mounts),
                }
            ]
            c.pop("workingDir", None)
            for k in ("livenessProbe", "readinessProbe", "startupProbe"):
                c.pop(k, None)
            c["resources"] = {
                "requests": {"cpu": "100m", "memory": "128Mi"},
                "limits": {"cpu": "100m", "memory": "128Mi"},
            }
            smoke = {
                "restartPolicy": "Never",
                "initContainers": [init],
                "containers": [c],
                "volumes": [
                    v for v in updated["volumes"] if v["name"] in {r["name"] for r in refs}
                ],
                "nodeSelector": {"kubernetes.io/arch": "amd64"},
            }
            for k in ("securityContext", "imagePullSecrets", "affinity"):
                if k in pod:
                    smoke[k] = pod[k]
            job = {
                "apiVersion": "batch/v1",
                "kind": "Job",
                "metadata": {"name": f"failure-image-check-{len(seen)}", "namespace": ns},
                "spec": {
                    "backoffLimit": 0,
                    "activeDeadlineSeconds": 240,
                    "ttlSecondsAfterFinished": 86400,
                    "template": {"spec": smoke},
                },
            }
            file = base / f"smoke-{len(seen)}.json"
            file.write_text(json.dumps(job))
            subprocess.run(["kubectl", "apply", "-f", str(file)], check=True)
(base / "patch-targets.json").write_text(json.dumps(patches))
print("patch targets", patches)
