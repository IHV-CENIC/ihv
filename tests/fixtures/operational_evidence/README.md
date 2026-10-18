# Retained operational regression snapshots

These byte-preserved JSON snapshots support the existing regression tests. They come from the
former `tmp/tasks/` evidence paths. They record historical observations and reviewed mutation
boundaries. They do not establish current cluster state.

The [provenance manifest](provenance.json) records each original path and SHA-256. Capture
files remain outside automatic formatting. The sensor reconciliation image input resides at
`sensors/chirpstack/reconciliation/sensor-store-parity.json`.
