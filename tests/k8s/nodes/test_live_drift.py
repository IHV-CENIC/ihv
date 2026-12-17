"""Compare the hostname lists of live consumers with the node exclusion registry."""

from copy import deepcopy
import gzip
import json

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest
from k8s.nodes.live_drift import consumer_index, live_drift, resource_path

_RECORD = {
    "reason": "Example hold.",
    "evidence": ["tests/k8s/nodes/test_live_drift.py"],
    "review_due": "2027-01-10",
    "last_reviewed": "2026-12-17",
}
REGISTRY = {
    "schema_version": 1,
    "owner": "IHV cluster operators",
    "review_interval_days": 30,
    "profiles": {"svc": ["a.example", "b.example"], "steps": ["c.example"]},
    "nodes": {host: _RECORD for host in ("a.example", "b.example", "c.example")},
    "targets": ["app.yaml", "backups.yaml", "values.yaml"],
}


def _affinity(*hosts):
    return {
        "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [
                    {
                        "matchExpressions": [
                            {
                                "key": "kubernetes.io/hostname",
                                "operator": "NotIn",
                                "values": list(hosts),
                            }
                        ]
                    }
                ]
            }
        }
    }


def _web(*hosts, steps="c.example"):
    pod = {
        "affinity": _affinity(*hosts),
        "containers": [
            {"name": "web", "env": [{"name": "MAP_STEP_AVOID_NODES", "value": steps}]}
        ],
    }
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": "web", "namespace": "ns1"},
        "spec": {"template": {"spec": pod}},
    }


def _backup(*hosts):
    return {
        "apiVersion": "batch/v1",
        "kind": "CronJob",
        "metadata": {"name": "backup", "namespace": "ns2"},
        "spec": {
            "jobTemplate": {"spec": {"template": {"spec": {"affinity": _affinity(*hosts)}}}}
        },
    }


@pytest.fixture
def root(tmp_path):
    once = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": "once", "namespace": "ns1"},
        "spec": {"template": {"spec": {"affinity": _affinity("a.example", "b.example")}}},
    }
    service = {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "web"}}
    (tmp_path / "app.yaml").write_text(
        yaml.safe_dump_all([_web("a.example", "b.example"), service, once])
    )
    backups = {
        "apiVersion": "v1",
        "kind": "List",
        "items": [_backup("a.example", "b.example")],
    }
    (tmp_path / "backups.yaml").write_text(yaml.safe_dump(backups))
    (tmp_path / "values.yaml").write_text(yaml.safe_dump({"affinity": _affinity("c.example")}))
    return tmp_path


def test_the_index_names_each_live_consumer_and_its_profiles(root):
    """Index Deployments and List items by profile, and name what no live object holds."""
    index = consumer_index(REGISTRY, root)
    assert index["consumers"] == [
        {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "namespace": "ns1",
            "name": "web",
            "profiles": ["steps", "svc"],
        },
        {
            "apiVersion": "batch/v1",
            "kind": "CronJob",
            "namespace": "ns2",
            "name": "backup",
            "profiles": ["svc"],
        },
    ]
    assert index["unchecked"] == ["app.yaml: Job ns1/once", "values.yaml"]


def test_the_index_refuses_a_hostname_list_that_matches_no_profile(root):
    """Stop the publish, so that the weekly report never compares against a guess."""
    (root / "app.yaml").write_text(yaml.safe_dump(_web("a.example")))
    with pytest.raises(ValueError, match="app.yaml: Deployment ns1/web"):
        consumer_index(REGISTRY, root)


def test_live_lists_that_match_the_registry_report_no_drift(root):
    """Compare sets, so that the order of hosts in a live list does not matter."""
    index = consumer_index(REGISTRY, root)
    live = {
        ("Deployment", "ns1", "web"): _web("b.example", "a.example"),
        ("CronJob", "ns2", "backup"): _backup("a.example", "b.example"),
    }
    report = live_drift(
        REGISTRY, index, lambda entry: live[entry["kind"], entry["namespace"], entry["name"]]
    )
    assert report == {
        "checked": 2,
        "drift": [],
        "absent": [],
        "unchecked": ["app.yaml: Job ns1/once", "values.yaml"],
    }


def test_drift_names_the_hosts_that_each_live_list_misses_or_adds(root):
    """Report each changed list with its profile, and each consumer that is not live."""
    index = consumer_index(REGISTRY, root)
    live = {("Deployment", "ns1", "web"): _web("a.example", "old.example", steps="")}
    report = live_drift(
        REGISTRY,
        index,
        lambda entry: live.get((entry["kind"], entry["namespace"], entry["name"])),
    )
    assert report["drift"] == [
        {
            "kind": "Deployment",
            "namespace": "ns1",
            "name": "web",
            "profile": "steps",
            "missing_hosts": ["c.example"],
            "extra_hosts": [],
        },
        {
            "kind": "Deployment",
            "namespace": "ns1",
            "name": "web",
            "profile": "svc",
            "missing_hosts": ["b.example"],
            "extra_hosts": ["old.example"],
        },
    ]
    assert report["absent"] == ["CronJob ns2/backup"]


def test_the_report_reads_the_registry_that_was_published(root):
    """A registry change without a new apply shows as drift in the next weekly report."""
    index = consumer_index(REGISTRY, root)
    published = deepcopy(REGISTRY)
    published["profiles"]["svc"].append("new.example")
    live = {
        ("Deployment", "ns1", "web"): _web("a.example", "b.example"),
        ("CronJob", "ns2", "backup"): _backup("a.example", "b.example"),
    }
    report = live_drift(
        published, index, lambda entry: live[entry["kind"], entry["namespace"], entry["name"]]
    )
    assert [(item["name"], item["missing_hosts"]) for item in report["drift"]] == [
        ("web", ["new.example"]),
        ("backup", ["new.example"]),
    ]


def test_each_consumer_kind_has_a_read_only_api_path():
    """Read namespaced objects through the core or the group API path of their kind."""
    assert resource_path(
        {"apiVersion": "v1", "kind": "ConfigMap", "namespace": "n", "name": "c"}
    ) == ("/api/v1/namespaces/n/configmaps/c")
    assert (
        resource_path(
            {
                "apiVersion": "postgresql.cnpg.io/v1",
                "kind": "Cluster",
                "namespace": "n",
                "name": "db",
            }
        )
        == "/apis/postgresql.cnpg.io/v1/namespaces/n/clusters/db"
    )
    with pytest.raises(ValueError, match="Ingress"):
        resource_path(
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "Ingress",
                "namespace": "n",
                "name": "i",
            }
        )


def test_our_manifests_give_an_index_that_the_review_can_read():
    """Index every consumer of our registry, and keep the published archive mountable."""
    index = consumer_index(load_manifest(MANIFEST), ROOT)
    for entry in index["consumers"]:
        resource_path(entry)
    kinds = {entry["kind"] for entry in index["consumers"]}
    assert {"CronJob", "Deployment", "StatefulSet", "Cluster", "ConfigMap"} <= kinds
    assert "ingestion/deploy/dagster/k8s/dagster.yaml" not in " ".join(index["unchecked"])
    archive = gzip.compress(json.dumps(index).encode(), compresslevel=6, mtime=0)
    assert len(archive) < 16 * 1024


def test_settings_text_counts_once_and_the_apply_annotation_not_at_all(tmp_path):
    """Read lists in ConfigMap text, but not the copy that kubectl apply keeps in metadata."""
    data_text = (
        "env_vars:\n  - X_STEP_AVOID_NODES=c.example # node-exclusions-csv: steps\n"
        "affinity:\n  matchExpressions:\n    - key: kubernetes.io/hostname\n"
        "      operator: NotIn\n      values: # node-exclusions: svc\n"
        "        - a.example\n        - b.example\n"
    )
    settings = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": "settings", "namespace": "ns1"},
        "data": {"settings.yaml": data_text},
    }
    (tmp_path / "settings.yaml").write_text(yaml.safe_dump(settings))
    registry = {"profiles": REGISTRY["profiles"], "targets": ["settings.yaml"]}
    index = consumer_index(registry, tmp_path)
    assert index["consumers"][0]["profiles"] == ["steps", "svc"]

    live = deepcopy(settings)
    live["metadata"]["annotations"] = {
        "kubectl.kubernetes.io/last-applied-configuration": json.dumps(settings)
    }
    assert live_drift(registry, index, lambda entry: live)["drift"] == []


def test_the_report_fails_on_drift_or_on_a_consumer_without_a_live_object(
    root, tmp_path, monkeypatch, capsys
):
    """Exit 1 on drift or an absent consumer, which can also mean a stale index."""
    from k8s.nodes import live_drift as module
    from k8s.runtime import k8s_service_account

    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "consumers.json.gz"
    consumers.write_bytes(gzip.compress(json.dumps(consumer_index(REGISTRY, root)).encode()))
    live = {
        "/apis/apps/v1/namespaces/ns1/deployments/web": _web("a.example", "b.example"),
        "/apis/batch/v1/namespaces/ns2/cronjobs/backup": _backup("a.example", "b.example"),
    }

    class FakeClient:
        def request(self, path):
            if path not in live:
                raise k8s_service_account.KubernetesApiError("GET", path, 404, "not found")
            return live[path]

    monkeypatch.setattr(
        k8s_service_account.KubernetesServiceAccountClient,
        "from_environment",
        classmethod(lambda cls: FakeClient()),
    )
    args = ["report", "--manifest", str(registry), "--consumers", str(consumers)]
    assert module.main(args) == 0
    assert json.loads(capsys.readouterr().out)["checked"] == 2

    del live["/apis/batch/v1/namespaces/ns2/cronjobs/backup"]
    assert module.main(args) == 1
    assert json.loads(capsys.readouterr().out)["absent"] == ["CronJob ns2/backup"]
