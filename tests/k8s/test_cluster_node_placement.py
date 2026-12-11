"""Require shared exclusions alongside mutable Splat host pools."""

from copy import deepcopy
import json

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST, constrain_job_nodes, load_manifest
from tests.support.k8s_manifest_support import pod_spec_of


def job(terms=None):
    pod = {"nodeSelector": {"kubernetes.io/arch": "amd64"}}
    if terms is not None:
        pod["affinity"] = {
            "nodeAffinity": {
                "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": terms},
                "preferredDuringSchedulingIgnoredDuringExecution": [
                    {"weight": 1, "preference": {"matchExpressions": []}}
                ],
            }
        }
    return {"kind": "Job", "spec": {"template": {"spec": pod}}}


def test_exclusions_are_anded_into_every_existing_or_term_without_mutation():
    """AND the exclusions and host pool into every existing OR term, and keep the input."""
    original = job(
        [
            {"matchExpressions": [{"key": "zone", "operator": "In", "values": ["west"]}]},
            {
                "matchFields": [
                    {"key": "metadata.name", "operator": "In", "values": ["healthy"]}
                ]
            },
        ]
    )
    before = deepcopy(original)
    result = constrain_job_nodes(
        original,
        profiles=["dagster-runs"],
        eligible_nodes=["healthy", "other"],
        avoid_nodes=["transient"],
    )
    assert original == before
    pod = pod_spec_of(result)
    assert pod["nodeSelector"] == pod_spec_of(original)["nodeSelector"]
    terms = pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    expected = set(load_manifest(MANIFEST)["profiles"]["dagster-runs"]) | {"transient"}
    for term in terms:
        assert any(
            e["operator"] == "NotIn" and set(e["values"]) == expected
            for e in term["matchExpressions"]
        )
        assert any(
            e["operator"] == "In" and e["values"] == ["healthy", "other"]
            for e in term["matchExpressions"]
        )
    assert terms[0]["matchExpressions"][0]["key"] == "zone"
    assert (
        terms[1]["matchFields"]
        == pod_spec_of(before)["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][1]["matchFields"]
    )


@pytest.mark.parametrize("terms", [[], [{}]])
def test_match_nothing_affinity_does_not_become_permissive(terms):
    """Reject empty node selector terms instead of turning them into a permissive term."""
    with pytest.raises(ValueError, match="empty"):
        constrain_job_nodes(job(terms), profiles=["dagster-runs"])


def test_unknown_profile_and_fully_excluded_pool_fail_closed():
    """Reject an unknown profile and a host pool that the exclusions empty completely."""
    with pytest.raises(ValueError, match="profile"):
        constrain_job_nodes(job(), profiles=["typo"])
    bad = load_manifest(MANIFEST)["profiles"]["dagster-runs"][0]
    with pytest.raises(ValueError, match="eligible"):
        constrain_job_nodes(job(), profiles=["dagster-runs"], eligible_nodes=[bad])


def test_workload_scope_and_runtime_pool_changes(tmp_path):
    """Exclude only the named profile's hosts from the given registry, then add the pool."""
    record = {
        "reason": "Fixture outage",
        "evidence": ["fixture"],
        "last_reviewed": "2026-01-01",
        "review_due": "2026-01-02",
    }
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "owner": "fixture",
                "review_interval_days": 7,
                "profiles": {"dagster-runs": ["worker-host"], "backup": ["backup-host"]},
                "nodes": {"worker-host": record, "backup-host": record},
                "targets": [],
            }
        )
    )
    result = constrain_job_nodes(
        job(),
        profiles=["dagster-runs"],
        eligible_nodes=["new-host"],
        registry_path=registry_path,
    )
    expressions = pod_spec_of(result)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"]
    assert expressions == [
        {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": ["worker-host"]},
        {"key": "kubernetes.io/hostname", "operator": "In", "values": ["new-host"]},
    ]
