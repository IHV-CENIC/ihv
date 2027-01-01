#!/usr/bin/env python3
# Check the newest East Qdrant snapshot against its receipt, and write its name for the
# restore container. The init container of the Pod in pod.yaml runs this file.
import hashlib
import json
from pathlib import Path
import re

root = Path("/backup")
name = (root / "latest-success").read_text(encoding="utf-8").strip()
if not re.fullmatch(r"full-snapshot-[0-9-]+\.snapshot", name):
    raise RuntimeError("The East snapshot name is invalid.")
receipt = json.loads((root / "receipts" / (name + ".json")).read_text())
if receipt["name"] != name or not re.fullmatch(r"[0-9a-f]{64}", receipt["sha256"]):
    raise RuntimeError("The East snapshot receipt is invalid.")
if not receipt["collections"] or any(count <= 0 for count in receipt["collections"].values()):
    raise RuntimeError("The East snapshot has no recorded points.")
digest = hashlib.sha256()
size = 0
with (root / "snapshots" / name).open("rb") as source:
    while chunk := source.read(1024 * 1024):
        digest.update(chunk)
        size += len(chunk)
if size != receipt["size"] or digest.hexdigest() != receipt["sha256"]:
    raise RuntimeError("The East snapshot failed checksum verification.")
Path("/run/snapshot-name").write_text(name + "\n", encoding="utf-8")
print("East-only snapshot checksum verified:", name, size)
