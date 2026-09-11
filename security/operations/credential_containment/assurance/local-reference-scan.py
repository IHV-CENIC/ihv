import json
import subprocess
from pathlib import Path

root = Path("tmp/task-credential-containment")
plan = json.loads((root / "device-token-plan.secret.json").read_text())
needles = [(d["name"], d["before"]["credentialsId"]) for d in plan["devices"]]
needles.append(
    (
        "exposed verifier key",
        Path("tmp/task-packet-permanent/verification-key.secret").read_text(),
    )
)
files = subprocess.check_output(
    [
        "rg",
        "--files",
        "--hidden",
        "--no-ignore",
        "-g",
        ".env*",
        "-g",
        "*secret*",
        "-g",
        "!tmp/**",
        "-g",
        "!.git/**",
        "-g",
        "!.venv/**",
        "-g",
        "!**/node_modules/**",
    ],
    text=True,
).splitlines()
out = []
for name in files:
    p = Path(name)
    if not p.is_file() or p.stat().st_size > 2000000:
        continue
    raw = p.read_bytes()
    matched = [label for label, value in needles if value.encode() in raw]
    if matched:
        out.append({"path": name, "old_credential_labels": matched})
(root / "assurance/local-reference-scan.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps({"files_scanned": len(files), "old_references": out}, indent=2))
