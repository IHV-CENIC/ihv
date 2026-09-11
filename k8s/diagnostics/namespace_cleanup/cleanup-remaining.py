import json
import sys
from pathlib import Path
from kubernetes import client

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from k8s.diagnostics.namespace_cleanup.cleanup_journal import CleanupJournal  # noqa: E402
from k8s.diagnostics.namespace_cleanup.resource_selection import (  # noqa: E402
    cleanup_remaining_resources,
)

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18091"
client.Configuration.set_default(cfg)
c = client.CoreV1Api()
a = client.AppsV1Api()
b = client.BatchV1Api()
out = Path("tmp/namespace-cleanup-20260910")
events = (
    json.loads((out / "actions.json").read_text()) if (out / "actions.json").exists() else []
)


journal = CleanupJournal(client.ApiClient(), out, events)

cleanup_remaining_resources(c, a, b, journal, reread_viewer_services=True)
print("DONE", journal.action_count, flush=True)
