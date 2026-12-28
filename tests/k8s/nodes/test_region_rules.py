"""Keep each Pod in North America, and in us-west only when a West claim needs it.

A West preference alone let the scheduler start kafka-0 and a bucket-mirror Pod in Korea on
December 28, 2026. So each node affinity that prefers us-west also requires a North America
region, or us-west itself. A Pod requires us-west only when it reads a West CephFS claim in
bulk, or mounts a West rook-ceph-block claim. ``WEST_REQUIRED`` names each such Pod template
and that claim. The scans read tracked YAML outside ``tmp/``, where task records keep Pods as
the cluster rendered them.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
from pathlib import Path
import subprocess
from typing import Any

import yaml

from k8s.nodes.region_rules import (
    NORTH_AMERICA,
    REGION_LABEL,
    north_america_expression,
    set_region,
    west_expression,
    west_preference,
)
from tests.support.k8s_manifest_support import (
    NORTH_AMERICA_EXPRESSION,
    WEST_EXPRESSION,
    WEST_PREFERENCE,
    pod_spec_of,
)

ROOT = Path(__file__).resolve().parents[3]
HOSTS = {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": ["bad.example.org"]}
ZONE = {
    "weight": 10,
    "preference": {
        "matchExpressions": [
            {"key": "topology.kubernetes.io/zone", "operator": "In", "values": ["a"]}
        ]
    },
}
# The storage class of the West block pool. The other regions add a suffix, such as -east.
WEST_BLOCK_CLASS = "rook-ceph-block"
TIMESCALEDB_WEST_PATCH = "sensors/influxdb/runtime/timescaledb-west.patch.yaml"
# Two Helm templates of the paused Argo chart do not parse as YAML. Neither names a region.
UNPARSED = {
    "splat/_wip/helm/splat-argo/templates/gpu-semaphore.configmap.yaml",
    "splat/_wip/helm/splat-argo/templates/workflowtemplate.yaml",
}
# Each Pod template that requires us-west, and the West claim that it needs. A reader of a
# West CephFS claim in another region ran four times slower on December 8, 2026. A claim of
# a StatefulSet is the name of its volume claim template.
WEST_REQUIRED = {
    # Bulk reads and writes of a West CephFS claim.
    (
        "ingestion/deploy/dagster/k8s/dagster-pvc-webdav.yaml",
        "Deployment/ihv-dagster-webdav",
    ): "map-dagster-data-west-v1",
    (
        "map/k8s/direct-odm-big-sets-resubmitter.yaml",
        "CronJob/map-direct-odm-big-sets-20261027-r2",
    ): "map-dagster-data-west-v1",
    (
        "sensors/influxdb/influxdb-metadata-snapshot-patch.yaml",
        "CronJob/influxdb-metadata-snapshot",
    ): "influx-backup",
    (
        "sensors/influxdb/runtime/influxdb-metadata-snapshot.yaml",
        "CronJob/influxdb-metadata-snapshot",
    ): "influx-backup",
    (
        "sensors/influxdb/runtime/influxdb-restore-drill.yaml",
        "CronJob/influxdb-restore-drill",
    ): "influx-backup",
    (
        "sensors/influxdb/runtime/influxdb-snapshot-check-west.yaml",
        "CronJob/influxdb-snapshot-check-west",
    ): "influx-backup",
    (
        "storage/k8s/cvat-backend-backup.yaml",
        "CronJob/cvat-backend-backup-west",
    ): "cvat-backend-data-west-v1",
    (
        "storage/k8s/cvat-backend-backup.yaml",
        "CronJob/cvat-backend-backup-central",
    ): "cvat-backend-data-west-v1",
    (
        "storage/k8s/cvat-backend-backup.yaml",
        "CronJob/cvat-backend-backup-east",
    ): "cvat-backend-data-west-v1",
    (
        "storage/k8s/cvat-coordinated-backup.yaml",
        "CronJob/cvat-coordinated-backup-east",
    ): "cvat-backend-data-west-v1",
    (
        "storage/k8s/dagster-artifacts-east.yaml",
        "CronJob/map-dagster-artifacts-east",
    ): "map-dagster-data-west-v1",
    (
        "storage/k8s/ihv-data-cephfs-east-mirror.yaml",
        "CronJob/ihv-data-mirror-east",
    ): "ihv-data-cephfs-west-v1",
    (
        "storage/k8s/ihv-data-cephfs-pacific-mirror.yaml",
        "CronJob/ihv-data-mirror-pacific",
    ): "ihv-data-cephfs-west-v1",
    (
        "storage/k8s/west-shared-media-reconcile.job.yaml",
        "Job/ihv-west-shared-media-reconcile-delta-20261006",
    ): "ihv-data-cephfs-west-v1",
    (
        "storage/k8s/west-shared-media-stage.job.yaml",
        "Job/ihv-west-shared-media-stage-20261005",
    ): "ihv-data-cephfs-west-v1",
    ("vision/k8s/cvat-sam3-shim.yaml", "Deployment/cvat-sam3-shim"): "ihv-data-cephfs-west-v1",
    # A West rook-ceph-block claim.
    (
        "k8s/monitoring/alert-audit-postgres-walg.yaml",
        "CronJob/ihv-alert-audit-postgres-walg-retention",
    ): "ihv-alert-audit-postgres-walg-retention-scratch",
    (
        "map/k8s/postgis-west-walg.yaml",
        "CronJob/map-postgis-west-walg-retention",
    ): "map-postgis-west-walg-retention-scratch",
    (
        "sensors/influxdb/runtime/timescaledb-walg.yaml",
        "CronJob/thingsboard-timescaledb-walg-retention",
    ): "thingsboard-timescaledb-walg-retention-scratch",
    (
        "sensors/thingsboard/k8s/native/01-coordination.yaml",
        "StatefulSet/thingsboard-native-zookeeper",
    ): "data",
    (
        "sensors/thingsboard/k8s/native/01-coordination.yaml",
        "StatefulSet/thingsboard-native-valkey-v3",
    ): "data",
    (
        "sensors/thingsboard/k8s/native/02-kafka.yaml",
        "StatefulSet/thingsboard-native-kafka",
    ): "data",
    (
        "sensors/thingsboard/k8s/native/postgres-walg.yaml",
        "CronJob/thingsboard-native-postgres-walg-retention",
    ): "thingsboard-native-postgres-walg-retention-scratch",
    ("splat/review/comments-deployment.yaml", "Deployment/splat-review-comments"): (
        "splat-review-comments"
    ),
    (
        "vision/cvat/k8s/cvat-postgres-walg.yaml",
        "CronJob/cvat-postgres-walg-retention",
    ): "cvat-postgres-walg-retention-scratch",
    (
        "vision/label-studio/k8s/label-studio-postgres-walg.yaml",
        "CronJob/label-studio-postgres-walg-retention",
    ): "label-studio-postgres-walg-retention-scratch",
    ("vision/label-studio/k8s/label-studio.yaml", "Deployment/label-studio"): (
        "label-studio-data"
    ),
}


def _tracked_documents() -> Iterator[tuple[str, Any]]:
    """Yield the path and each document of the tracked YAML files outside ``tmp/``."""
    names = subprocess.check_output(
        ["git", "ls-files", "*.yaml", "*.yml", ":!tmp/**"], cwd=ROOT, text=True
    ).splitlines()
    for name in names:
        text = (ROOT / name).read_text(encoding="utf-8")
        if name in UNPARSED:
            assert REGION_LABEL not in text, name
            continue
        for document in yaml.safe_load_all(text):
            yield name, document


def _node_affinities(node: Any, where: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield each ``nodeAffinity`` mapping in a document, also in Helm values."""
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{where}.{key}" if where else str(key)
            if key == "nodeAffinity" and isinstance(value, dict):
                yield path, value
            yield from _node_affinities(value, path)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from _node_affinities(item, f"{where}[{index}]")


def _required_terms(rules: dict[str, Any]) -> list[dict[str, Any]]:
    required = rules.get("requiredDuringSchedulingIgnoredDuringExecution") or {}
    return required.get("nodeSelectorTerms") or []


def _pod_templates() -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """Yield the path, kind and name, document, and Pod spec of each tracked Pod template."""
    for name, document in _tracked_documents():
        if not isinstance(document, dict) or "kind" not in document:
            continue
        if document["kind"] == "Pod":
            pod = document.get("spec")
        else:
            try:
                pod = pod_spec_of(document)
            except (KeyError, TypeError):
                continue
        if isinstance(pod, dict):
            workload = f"{document['kind']}/{document['metadata'].get('name')}"
            yield name, workload, document, pod


def _requires_west(pod: dict[str, Any]) -> bool:
    if (pod.get("nodeSelector") or {}).get(REGION_LABEL) == "us-west":
        return True
    rules = (pod.get("affinity") or {}).get("nodeAffinity") or {}
    return any(
        WEST_EXPRESSION in term.get("matchExpressions", []) for term in _required_terms(rules)
    )


def _claims(document: dict[str, Any], pod: dict[str, Any]) -> set[str]:
    claims = {
        volume["persistentVolumeClaim"]["claimName"]
        for volume in pod.get("volumes", [])
        if "persistentVolumeClaim" in volume
    }
    templates = document.get("spec", {}).get("volumeClaimTemplates", [])
    return claims | {template["metadata"]["name"] for template in templates}


def test_the_region_rules_match_the_literal_rules_of_the_tests() -> None:
    """The code writes the same rule that the manifests and the tests write."""
    assert north_america_expression() == NORTH_AMERICA_EXPRESSION
    assert west_expression() == WEST_EXPRESSION
    assert west_preference() == WEST_PREFERENCE
    assert NORTH_AMERICA[0] == "us-west"


def test_a_preferring_pod_gets_north_america_and_keeps_its_other_rules() -> None:
    """Each required term gets North America, and other expressions and preferences stay."""
    rules: dict[str, Any] = {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [
                {"matchExpressions": [dict(HOSTS)]},
                {"matchExpressions": []},
            ]
        },
        "preferredDuringSchedulingIgnoredDuringExecution": [ZONE],
    }

    assert set_region(rules, require_west=False) is rules
    assert _required_terms(rules) == [
        {"matchExpressions": [HOSTS, NORTH_AMERICA_EXPRESSION]},
        {"matchExpressions": [NORTH_AMERICA_EXPRESSION]},
    ]
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] == [ZONE, WEST_PREFERENCE]


def test_a_pod_without_a_required_term_gets_one() -> None:
    """An empty node affinity gets one required term and the West preference."""
    rules: dict[str, Any] = {}

    set_region(rules, require_west=False)

    assert _required_terms(rules) == [{"matchExpressions": [NORTH_AMERICA_EXPRESSION]}]
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] == [WEST_PREFERENCE]


def test_the_rule_replaces_an_earlier_one_in_both_directions() -> None:
    """A second call switches between require and prefer and never adds a copy."""
    rules: dict[str, Any] = {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [{"matchExpressions": [dict(HOSTS)]}]
        },
        "preferredDuringSchedulingIgnoredDuringExecution": [ZONE],
    }

    set_region(rules, require_west=False)
    set_region(rules, require_west=True)
    assert _required_terms(rules) == [{"matchExpressions": [HOSTS, WEST_EXPRESSION]}]
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] == [ZONE]

    set_region(rules, require_west=True)
    set_region(rules, require_west=False)
    set_region(rules, require_west=False)
    assert _required_terms(rules) == [{"matchExpressions": [HOSTS, NORTH_AMERICA_EXPRESSION]}]
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] == [ZONE, WEST_PREFERENCE]


def test_a_required_pod_without_other_preferences_has_no_preferred_rules() -> None:
    """A Pod that requires us-west keeps no empty preferred list."""
    rules: dict[str, Any] = {
        "preferredDuringSchedulingIgnoredDuringExecution": [WEST_PREFERENCE]
    }

    set_region(rules, require_west=True)

    assert rules == {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [{"matchExpressions": [WEST_EXPRESSION]}]
        }
    }


def test_each_west_preference_stays_in_north_america() -> None:
    """Each node affinity that prefers us-west requires North America or us-west in each term.

    The scan reads each ``nodeAffinity`` mapping, so it also covers the Helm values of
    JupyterHub and the CI runner manager.
    """
    misses = []
    for name, document in _tracked_documents():
        for where, rules in _node_affinities(document):
            preferred = rules.get("preferredDuringSchedulingIgnoredDuringExecution") or []
            if not any(
                WEST_EXPRESSION in (rule.get("preference") or {}).get("matchExpressions", [])
                for rule in preferred
            ):
                continue
            terms = _required_terms(rules)
            if not terms or not all(
                NORTH_AMERICA_EXPRESSION in term.get("matchExpressions", [])
                or WEST_EXPRESSION in term.get("matchExpressions", [])
                for term in terms
            ):
                misses.append(f"{name}: {where}")
    assert misses == []


def test_only_pods_with_a_west_claim_require_us_west() -> None:
    """Each Pod template that requires us-west is in ``WEST_REQUIRED`` and mounts its claim.

    Another Pod prefers us-west and requires North America. A merge patch has no containers
    and no volumes, so its base must name the same claim.
    """
    found = {}
    for name, workload, document, pod in _pod_templates():
        if _requires_west(pod):
            found[(name, workload)] = (document, pod)
    assert set(found) == set(WEST_REQUIRED)
    for (name, workload), claim in WEST_REQUIRED.items():
        document, pod = found[(name, workload)]
        if "containers" not in pod:
            assert any(
                other != name and kind_name == workload and base_claim == claim
                for (other, kind_name), base_claim in WEST_REQUIRED.items()
            ), name
            continue
        assert claim in _claims(document, pod), (name, workload)


def test_each_west_block_claim_template_keeps_its_pod_in_us_west() -> None:
    """A Pod template whose claim templates use ``rook-ceph-block`` requires us-west.

    The class names the block pool of West. On December 28, 2026, a West preference let
    kafka-0 start in Korea beside its claim, and ZooKeeper and Valkey had the same rule.
    """
    misses = [
        f"{name}: {workload}"
        for name, workload, document, pod in _pod_templates()
        if any(
            (template.get("spec") or {}).get("storageClassName") == WEST_BLOCK_CLASS
            for template in (document.get("spec") or {}).get("volumeClaimTemplates") or []
        )
        and not _requires_west(pod)
    ]
    assert misses == []


def test_the_west_timescaledb_patch_requires_us_west() -> None:
    """The patch of the West TimescaleDB cluster requires us-west, avoids the core-services
    nodes, and drops the preference.

    The live cluster ``thingsboard-timescaledb`` keeps its database on a ``rook-ceph-block``
    claim, and the repo has only this patch of it. Without a host list, its restart of
    December 28, 2026 placed it on an unstable node. A merge patch removes a key set to null.
    """
    patch = yaml.safe_load((ROOT / TIMESCALEDB_WEST_PATCH).read_text(encoding="utf-8"))
    rules = patch["spec"]["nodeAffinity"]
    registry = json.loads(
        (ROOT / "k8s/config/cluster-node-exclusions.json").read_text(encoding="utf-8")
    )

    assert _required_terms(rules) == [
        {
            "matchExpressions": [
                WEST_EXPRESSION,
                {
                    "key": "kubernetes.io/hostname",
                    "operator": "NotIn",
                    "values": registry["profiles"]["core-services"],
                },
            ]
        }
    ]
    assert "preferredDuringSchedulingIgnoredDuringExecution" in rules
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] is None
