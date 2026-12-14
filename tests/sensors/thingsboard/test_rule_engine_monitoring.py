"""Verify that the ThingsBoard rule engine exports its queue statistics for Prometheus."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path(__file__).parents[3]
NATIVE = ROOT / "sensors/thingsboard/k8s/native"
APPLICATION = NATIVE / "04-application.yaml"


def _environment(deployment: str) -> dict[str, str]:
    """Return the literal environment values of one container Deployment."""

    resource = manifest_resource(manifest_documents(APPLICATION), "Deployment", deployment)
    (container,) = resource["spec"]["template"]["spec"]["containers"]
    return {item["name"]: item["value"] for item in container["env"] if "value" in item}


def test_rule_engine_exports_prometheus_metrics_and_core_does_not():
    """Only the rule engine turns on the actuator Prometheus endpoint on its HTTP port."""

    rule_engine = _environment("thingsboard-native-rule-engine")
    assert rule_engine["METRICS_ENABLED"] == "true"
    assert rule_engine["METRICS_ENDPOINTS_EXPOSE"] == "prometheus"
    assert "METRICS_ENABLED" not in _environment("thingsboard-native-core")
