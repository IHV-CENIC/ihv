from pathlib import Path
import json
import subprocess

base = Path("tmp/task-logging-runtime")
for ns, name in json.loads((base / "patch-targets.json").read_text()):
    live = json.loads(
        subprocess.check_output(["kubectl", "-n", ns, "get", "cronjob", name, "-o", "json"])
    )
    old = next(
        w
        for w in json.loads(
            (
                base / ("ihv-live.json" if ns == "ihv-cenic" else "thingsboard-live.json")
            ).read_text()
        )["items"]
        if w["metadata"]["name"] == name
    )
    pod = live["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    original = old["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod == original, (ns, name, "concurrent spec change")
    patch = json.loads((base / f"patch-{ns}-{name}.json").read_text())
    patch[0]["value"] = live["metadata"]["resourceVersion"]
    path = base / f"patch-{ns}-{name}.json"
    path.write_text(json.dumps(patch))
    subprocess.run(
        [
            "kubectl",
            "-n",
            ns,
            "patch",
            "cronjob",
            name,
            "--type=json",
            "--patch-file",
            str(path),
        ],
        check=True,
    )
for n in range(1, 7):
    ns = "nrp-thingsboard" if n == 6 else "ihv-cenic"
    (base / f"smoke-{n}.log").write_bytes(
        subprocess.check_output(
            ["kubectl", "-n", ns, "logs", f"job/failure-image-check-{n}", "--all-containers"]
        )
    )
