"""Stop a mirror copy before it starts when a Ceph cluster of its claims has bad PGs."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import pytest

from storage.recovery.mirror import ceph_preflight, shared_media_mirror
from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of

# The Ceph namespace of each mirror claim: the clusterID of its storage class on December 30.
CLAIM_CEPH = {
    "ihv-data-cephfs-west-v1": "rook",
    "ihv-data-cephfs-east-v1": "rook-east",
    "ihv-data-cephfs": "rook-pacific",
}


def _vector(*namespaces: str) -> dict[str, Any]:
    """Return a Prometheus answer with one sample for each flagged namespace."""
    result = [{"metric": {"namespace": name}, "value": [0, "1"]} for name in namespaces]
    return {"status": "success", "data": {"resultType": "vector", "result": result}}


def test_a_flagged_cluster_stops_the_copy() -> None:
    """The query names each namespace, and a flagged one gives the reason to stop."""
    queries: list[str] = []

    def answer(query: str) -> object:
        queries.append(query)
        return _vector("rook-pacific")

    message = ceph_preflight.blocked_message(" rook, rook-pacific ,", answer)

    assert message is not None and "rook-pacific" in message
    assert queries == [
        "max by (namespace) "
        '(ceph_health_detail{name="PG_AVAILABILITY",namespace=~"rook|rook\\\\-pacific"}) > 0'
    ]


def test_healthy_clusters_let_the_copy_start() -> None:
    """An empty vector means that no cluster reports unavailable placement groups."""
    assert ceph_preflight.blocked_message("rook,rook-east", lambda _query: _vector()) is None


def _refuse(_query: str) -> object:
    raise OSError("connection refused")


@pytest.mark.parametrize(
    "answer",
    [
        _refuse,
        lambda _query: {"status": "error", "error": "bad query"},
        lambda _query: _vector("rook") | {"warnings": ["a store did not answer"]},
        lambda _query: {"status": "success", "data": {"resultType": "vector", "result": [{}]}},
    ],
    ids=["no-connection", "error", "partial", "no-namespace"],
)
def test_no_usable_answer_lets_the_copy_start(answer, capsys) -> None:
    """The check only saves a run that cannot finish, so a Prometheus fault starts the copy."""
    assert ceph_preflight.blocked_message("rook,rook-pacific", answer) is None
    assert "no answer from Prometheus" in capsys.readouterr().out


def test_an_empty_value_turns_the_check_off() -> None:
    """Without namespaces the check sends no query."""

    def answer(_query: str) -> object:
        raise AssertionError("no query expected")

    assert ceph_preflight.blocked_message(" , ", answer) is None


def test_the_copy_command_stops_before_the_writer_starts(monkeypatch, capsys) -> None:
    """The copy exits with its own status and never calls the writer."""
    monkeypatch.setenv(ceph_preflight.ENVIRONMENT, "rook,rook-pacific")
    monkeypatch.setattr(ceph_preflight, "_query", lambda _query: _vector("rook-pacific"))

    def copy_media(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the writer must not start")

    monkeypatch.setattr(shared_media_mirror.writer, "copy_media", copy_media)
    monkeypatch.setattr(sys, "argv", ["mirror", "copy"])

    with pytest.raises(SystemExit) as stopped:
        shared_media_mirror.main()

    assert stopped.value.code == ceph_preflight.BLOCKED_EXIT
    assert "unavailable placement groups in rook-pacific" in capsys.readouterr().err


@pytest.mark.parametrize(
    "manifest",
    [
        "storage/k8s/ihv-data-cephfs-east-mirror.yaml",
        "storage/k8s/ihv-data-cephfs-pacific-mirror.yaml",
    ],
)
def test_each_mirror_checks_the_ceph_clusters_of_its_claims(manifest: str) -> None:
    """The copy container names the Ceph namespaces of its source and mirror claims."""
    spec = pod_spec_of(manifest_resource(Path(manifest), "CronJob"))
    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in spec["volumes"]
        if "persistentVolumeClaim" in volume
    }
    (container,) = (item for item in spec["containers"] if item["name"] == "mirror")
    variables = {item["name"]: item.get("value") for item in container["env"]}
    expected = [CLAIM_CEPH[claims["source"]], CLAIM_CEPH[claims["mirror"]]]
    assert ceph_preflight.namespaces_from(variables[ceph_preflight.ENVIRONMENT]) == expected
