"""Run the live drift report from a workstation: read each consumer with kubectl."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest, read_json
from k8s.nodes.live_drift import UnreadableConsumer, live_drift, resource_path


def read(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Read one live consumer through kubectl get --raw."""
    done = subprocess.run(
        ["kubectl", "--context", "nautilus", "get", "--raw", resource_path(entry)],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode == 0:
        return json.loads(done.stdout)
    if "NotFound" in done.stderr or "not found" in done.stderr:
        return None
    raise UnreadableConsumer(done.stderr.strip()[-300:])


result = live_drift(load_manifest(MANIFEST), read_json(Path(sys.argv[1])), read)
print(json.dumps(result, indent=2))
