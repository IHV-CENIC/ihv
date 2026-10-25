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
journal = CleanupJournal(client.ApiClient(), out, [])

ns = "ihv-cenic"
for n in [
    "cvat-gateway-smoke-ucsb-20260818",
    "cvat-sam3-image-check",
    "field-capture-runtime-smoke-20260818",
    "field-capture-runtime-smoke-proof",
    "sam3-jh-env-check",
    "sorter-runtime-smoke-20260818",
    "sorter-runtime-smoke-proof",
]:
    p = c.read_namespaced_pod(n, ns)
    assert p.status is not None and p.metadata is not None
    assert p.status.phase == "Succeeded" and not p.metadata.owner_references
    journal.remove(p, c.delete_namespaced_pod)
j = b.read_namespaced_job("nodeodm-a5789c77", ns)
assert j.spec is not None and j.status is not None
assert j.metadata is not None and j.metadata.name
assert (
    j.spec.suspend
    and not j.status.active
    and not c.list_namespaced_pod(ns, label_selector="job-name=" + j.metadata.name).items
)
journal.remove(j, b.delete_namespaced_job)
cleanup_remaining_resources(c, a, b, journal, reread_viewer_services=False)
print("DONE", journal.action_count, flush=True)
