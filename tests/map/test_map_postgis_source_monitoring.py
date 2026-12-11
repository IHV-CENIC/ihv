"""Preserve retired native discovery without requiring the old writer to run."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents

MANIFEST = Path("map/k8s/postgis-source-monitoring.yaml")


def test_source_discovery_uses_cached_sidecar_endpoint():
    """The monitor scrapes the map-postgis metrics sidecar on port 8081 in ihv-cenic only."""
    service, monitor, alerts = manifest_documents(MANIFEST)
    assert service["spec"]["selector"] == {"app": "map-postgis"}
    assert service["spec"]["ports"] == [{"name": "metrics", "port": 8081, "targetPort": 8081}]
    assert monitor["spec"]["selector"]["matchLabels"] == service["metadata"]["labels"]
    endpoint = monitor["spec"]["endpoints"][0]
    assert endpoint["path"] == "/metrics" and endpoint["scrapeTimeout"] == "10s"
    assert monitor["spec"]["namespaceSelector"] == {"matchNames": ["ihv-cenic"]}
    assert all(d["metadata"]["namespace"] == "ihv-cenic" for d in [service, monitor, alerts])


def test_native_primary_alerts_are_retired():
    """The retained native volume must not require a running primary or sender metrics."""
    _, _, alerts = manifest_documents(MANIFEST)
    assert alerts["spec"]["groups"] == []
