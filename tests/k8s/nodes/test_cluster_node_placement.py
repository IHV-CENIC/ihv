"""Require shared exclusions alongside mutable Splat host pools."""

from copy import deepcopy
import gzip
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


def test_a_pod_gets_the_rules_of_a_job_template_and_another_kind_stays():
    """A bare Pod gets the exclusions of a Job's Pod template. A Deployment stays as it is.

    A reader Pod of ``k8s/jobs/reader_pod.py`` has no Job around it.
    """
    template = job(
        [{"matchExpressions": [{"key": "zone", "operator": "In", "values": ["w"]}]}]
    )
    pod = {"kind": "Pod", "spec": deepcopy(pod_spec_of(template))}
    placed = constrain_job_nodes(pod, profiles=["monitoring"])
    assert placed["spec"] == pod_spec_of(
        constrain_job_nodes(template, profiles=["monitoring"])
    )
    assert placed["spec"] != pod["spec"]
    deployment = {"kind": "Deployment", "spec": {"template": {"spec": {}}}}
    assert constrain_job_nodes(deployment, profiles=["monitoring"]) == deployment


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


def _excluded_hosts(placed):
    (term,) = pod_spec_of(placed)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    return {
        host
        for expression in term["matchExpressions"]
        if expression["operator"] == "NotIn"
        for host in expression["values"]
    }


def test_a_deployed_process_reads_the_published_list_again_for_each_job(tmp_path, monkeypatch):
    """Read the gzip list that IHV_NODE_EXCLUSIONS_PATH names, and see a new list at once.

    Dagster Pods mount this file from a ConfigMap, so a list change needs no image build. A
    missing file stops the placement, so that no Job starts without its exclusions.
    """
    registry = load_manifest(MANIFEST)
    runs = registry["profiles"]["dagster-runs"]
    added = sorted(set(registry["nodes"]) - set(runs))[0]
    published = tmp_path / "cluster-node-exclusions.json.gz"
    monkeypatch.setenv("IHV_NODE_EXCLUSIONS_PATH", str(published))

    published.write_bytes(gzip.compress(json.dumps(registry).encode()))
    assert _excluded_hosts(constrain_job_nodes(job(), profiles=["dagster-runs"])) == set(runs)

    # The classes give the lists, so a new hold changes the list.
    changed = deepcopy(registry)
    changed["nodes"][added] = {**changed["nodes"][added], "classes": ["unusable"]}
    changed["nodes"][added].pop("holds", None)
    published.write_bytes(gzip.compress(json.dumps(changed).encode()))
    assert _excluded_hosts(constrain_job_nodes(job(), profiles=["dagster-runs"])) == {
        *runs,
        added,
    }

    published.unlink()
    with pytest.raises(FileNotFoundError):
        constrain_job_nodes(job(), profiles=["dagster-runs"])


def test_a_checkout_reads_the_repository_list_when_no_variable_names_one(monkeypatch):
    """Use k8s/config/cluster-node-exclusions.json in a checkout, as CI and our scripts do."""
    monkeypatch.delenv("IHV_NODE_EXCLUSIONS_PATH", raising=False)
    assert load_manifest() == load_manifest(MANIFEST)


def test_a_truncated_published_list_stops_the_placement(tmp_path, monkeypatch):
    """Refuse a damaged archive, so that no Job starts with part of its exclusions."""
    published = tmp_path / "cluster-node-exclusions.json.gz"
    published.write_bytes(gzip.compress(MANIFEST.read_bytes())[:-1])
    monkeypatch.setenv("IHV_NODE_EXCLUSIONS_PATH", str(published))
    with pytest.raises(EOFError):
        constrain_job_nodes(job(), profiles=["dagster-runs"])
