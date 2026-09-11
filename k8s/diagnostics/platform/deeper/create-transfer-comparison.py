import json
import subprocess
from pathlib import Path

p = Path("tmp/platform-20260910")
code = (p / "deeper/image-transfer.py").read_text()
code = code.replace(
    "manifest=json.loads(get('manifests/'+manifest_digest));cfg=manifest['config'];",
    "raw_manifest=get('manifests/'+manifest_digest);print(json.dumps({'manifest_bytes':len(raw_manifest),'manifest_hash':'sha256:'+hashlib.sha256(raw_manifest).hexdigest(),'expected_digest':manifest_digest}),flush=True);manifest=json.loads(raw_manifest);cfg=manifest['config'];",
)
for source, name, command in [
    (
        "deeper/image-transfer-job.json",
        "ihv-platform-manifest-transfer-20260910",
        ["python3", "-c", code],
    ),
    ("ihv-platform-pull-nebraska-20260910.json", "ihv-platform-pull-recheck-20260910", None),
]:
    d = json.loads((p / source).read_text())
    d["metadata"]["name"] = name
    if command:
        d["spec"]["template"]["spec"]["containers"][0]["command"] = command
    f = p / "deeper" / (name + ".json")
    f.write_text(json.dumps(d))
    subprocess.run(["kubectl", "create", "-f", str(f)], check=True)
