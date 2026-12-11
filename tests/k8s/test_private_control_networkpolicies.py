"""Keep private control traffic within the project's workload boundaries."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_documents


POLICIES = manifest_documents(Path("k8s/networking/private-control-networkpolicies.yaml"))


def test_private_controls_allow_only_local_workloads() -> None:
    """Admit ingress only from same-namespace Pods, never JupyterHub user servers."""
    assert len(POLICIES) == 9
    for policy in POLICIES:
        namespace = policy["metadata"]["namespace"]
        assert namespace in {"ihv-cenic", "nrp-thingsboard"}
        assert policy["spec"]["policyTypes"] == ["Ingress"]
        assert policy["spec"]["podSelector"]
        assert len(policy["spec"]["ingress"]) == 1
        rule = policy["spec"]["ingress"][0]
        assert len(rule["from"]) == 1
        assert set(rule["from"][0]) == {"podSelector"}
        assert rule["ports"]
        if namespace == "ihv-cenic":
            expressions = rule["from"][0]["podSelector"]["matchExpressions"]
            assert {
                "key": "hub.jupyter.org/username",
                "operator": "DoesNotExist",
            } in expressions
            assert {
                "key": "component",
                "operator": "NotIn",
                "values": ["singleuser-server"],
            } in expressions
