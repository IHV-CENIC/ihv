"""Compare the hostname lists of live consumers with the node exclusion registry."""

from copy import deepcopy
import gzip
import json

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest
from k8s.nodes.live_drift import (
    REVIEW_MANIFEST,
    consumer_index,
    hostname_lists,
    live_drift,
    render_role_names,
    resource_path,
)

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
        "stricter": [],
        "absent": [],
        "unreadable": [],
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
    """Index every consumer of our registry, and keep the published archive mountable.

    The report tries each order of the lists of one consumer that drift, so a consumer keeps at
    most 4 lists.
    """
    index = consumer_index(load_manifest(MANIFEST), ROOT)
    for entry in index["consumers"]:
        resource_path(entry)
        assert len(entry["profiles"]) <= 4, entry["name"]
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


def test_the_report_fails_on_a_consumer_without_a_live_object(
    root, tmp_path, monkeypatch, capsys
):
    """Exit 1 on an absent consumer, which can also mean a stale index."""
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


def test_the_index_names_a_job_with_only_a_generated_name_by_its_prefix(tmp_path):
    """Name a one-off Job that has only a ``generateName`` by that prefix, not by None."""
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"generateName": "schema-", "namespace": "ns1"},
        "spec": {"template": {"spec": {"affinity": _affinity("c.example")}}},
    }
    (tmp_path / "schema.yaml").write_text(yaml.safe_dump(job))
    registry = {"profiles": REGISTRY["profiles"], "targets": ["schema.yaml"]}
    assert consumer_index(registry, tmp_path)["unchecked"] == ["schema.yaml: Job ns1/schema-*"]


def test_each_drifted_list_goes_to_the_profile_it_overlaps_most_in_total():
    """Match two drifted lists of one object to their profiles by the largest total overlap.

    The larger profile overlaps the smaller profile's list more than its own. A match that
    takes one profile at a time would give that list to the larger profile.
    """
    registry = {
        "profiles": {
            "big": ["a.example", "b.example", "c.example", "d.example"],
            "small": ["c.example", "d.example"],
        }
    }
    entry = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "namespace": "ns1",
        "name": "web",
        "profiles": ["big", "small"],
    }
    index = {"consumers": [entry], "unchecked": []}
    live = _web("a.example", steps="c.example,d.example,x.example")
    report = live_drift(registry, index, lambda _: live)
    assert [(d["profile"], d["missing_hosts"], d["extra_hosts"]) for d in report["drift"]] == [
        ("big", ["b.example", "c.example", "d.example"], [])
    ]
    assert [(d["profile"], d["extra_hosts"]) for d in report["stricter"]] == [
        ("small", ["x.example"])
    ]


def test_a_list_that_only_adds_hosts_is_stricter_and_passes_the_report(
    root, tmp_path, monkeypatch, capsys
):
    """Pass a live list that keeps every registry host and adds more, and name it.

    Such a list keeps the object off more nodes than the registry asks, for example a database
    Cluster that waits for a coordinated restart. A list that lacks a registry host is drift,
    which the report names and does not fail for.
    """
    from k8s.nodes import live_drift as module
    from k8s.runtime import k8s_service_account

    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "consumers.json.gz"
    consumers.write_bytes(gzip.compress(json.dumps(consumer_index(REGISTRY, root)).encode()))
    live = {
        "/apis/apps/v1/namespaces/ns1/deployments/web": _web("a.example", "b.example"),
        "/apis/batch/v1/namespaces/ns2/cronjobs/backup": _backup(
            "a.example", "b.example", "extra.example"
        ),
    }

    class FakeClient:
        def request(self, path):
            return live[path]

    monkeypatch.setattr(
        k8s_service_account.KubernetesServiceAccountClient,
        "from_environment",
        classmethod(lambda cls: FakeClient()),
    )
    args = ["report", "--manifest", str(registry), "--consumers", str(consumers)]
    assert module.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["drift"] == []
    assert report["stricter"] == [
        {
            "kind": "CronJob",
            "namespace": "ns2",
            "name": "backup",
            "profile": "svc",
            "missing_hosts": [],
            "extra_hosts": ["extra.example"],
        }
    ]

    live["/apis/batch/v1/namespaces/ns2/cronjobs/backup"] = _backup(
        "a.example", "extra.example"
    )
    assert module.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["stricter"] == []
    assert [(d["missing_hosts"], d["extra_hosts"]) for d in report["drift"]] == [
        (["b.example"], ["extra.example"])
    ]


def test_the_report_names_an_unreadable_consumer_and_still_reads_the_others(
    root, tmp_path, monkeypatch, capsys
):
    """Record a refused or failed read, read the next consumer, and exit 1 at the end."""
    from k8s.nodes import live_drift as module
    from k8s.runtime import k8s_service_account

    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "consumers.json.gz"
    consumers.write_bytes(gzip.compress(json.dumps(consumer_index(REGISTRY, root)).encode()))
    backup = "/apis/batch/v1/namespaces/ns2/cronjobs/backup"

    class FakeClient:
        def request(self, path):
            if path != backup:
                raise k8s_service_account.KubernetesApiError("GET", path, 403, "forbidden")
            return _backup("a.example", "b.example")

    monkeypatch.setattr(
        k8s_service_account.KubernetesServiceAccountClient,
        "from_environment",
        classmethod(lambda cls: FakeClient()),
    )
    args = ["report", "--manifest", str(registry), "--consumers", str(consumers)]
    assert module.main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["drift"] == [] and report["absent"] == []
    (unreadable,) = report["unreadable"]
    assert unreadable["consumer"] == "Deployment ns1/web"
    assert "403" in unreadable["error"]


ROLE_TEXT = """rules:
  - apiGroups: [batch]
    resources: [cronjobs]
    resourceNames: # node-consumers: ns1 CronJob
      - stale
    verbs: [get]
  - apiGroups: [apps]
    resources: [deployments]
    resourceNames: # node-consumers: ns1 Deployment
    verbs: [get]
"""


def test_the_sync_fills_each_marked_role_rule_with_its_consumer_names():
    """Name each consumer of the rule's namespace and kind, in order, and no other object."""
    consumers = [
        {"kind": "CronJob", "namespace": "ns1", "name": "backup-b"},
        {"kind": "CronJob", "namespace": "ns1", "name": "backup-a"},
        {"kind": "CronJob", "namespace": "ns2", "name": "other"},
        {"kind": "Deployment", "namespace": "ns1", "name": "web"},
    ]
    assert render_role_names(ROLE_TEXT, consumers) == ROLE_TEXT.replace(
        "      - stale\n", "      - backup-a\n      - backup-b\n"
    ).replace("ns1 Deployment\n", "ns1 Deployment\n      - web\n")


def test_the_sync_refuses_a_marked_role_rule_without_consumers():
    """Refuse an empty name list, because RBAC reads a rule without names as every name."""
    consumers = [{"kind": "CronJob", "namespace": "ns1", "name": "backup"}]
    with pytest.raises(ValueError, match="ns1 Deployment"):
        render_role_names(ROLE_TEXT, consumers)


def test_the_review_roles_name_the_consumers_of_our_manifests():
    """Keep the Role names in step with the index, so a new consumer needs only a sync."""
    text = REVIEW_MANIFEST.read_text()
    index = consumer_index(load_manifest(MANIFEST), ROOT)
    assert render_role_names(text, index["consumers"]) == text


def test_the_review_job_outlives_a_report_whose_reads_all_time_out():
    """Let each read wait its full timeout before the deadline ends the Pod and its logs."""
    import inspect

    from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

    timeout = inspect.signature(KubernetesServiceAccountClient.request).parameters["timeout"]
    index = consumer_index(load_manifest(MANIFEST), ROOT)
    (cronjob,) = [
        doc
        for doc in yaml.safe_load_all(REVIEW_MANIFEST.read_text())
        if doc and doc["kind"] == "CronJob"
    ]
    deadline = cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"]
    assert deadline >= len(index["consumers"]) * timeout.default + 120


VALUES_TEXT = """# node-consumer: apps/v1 StatefulSet ns1/cache svc
# node-consumer: v1 ConfigMap ns1/runner-settings steps,svc
server:
  values: # node-exclusions: svc
    - a.example
    - b.example
runner: |
  STEP_AVOID_NODES=c.example # node-exclusions-csv: steps
gpu:
  values: # node-exclusions: gpu
    - d.example
"""


def test_the_index_reads_the_live_objects_that_a_values_file_names(tmp_path):
    """Index each object that a values file names, and name each profile that none covers."""
    registry = deepcopy(REGISTRY)
    registry["profiles"]["gpu"] = ["d.example"]
    registry["targets"] = ["values.yaml"]
    (tmp_path / "values.yaml").write_text(VALUES_TEXT)
    index = consumer_index(registry, tmp_path)
    assert index["consumers"] == [
        {
            "apiVersion": "apps/v1",
            "kind": "StatefulSet",
            "namespace": "ns1",
            "name": "cache",
            "profiles": ["svc"],
        },
        {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "namespace": "ns1",
            "name": "runner-settings",
            "profiles": ["steps", "svc"],
        },
    ]
    assert index["unchecked"] == ["values.yaml: profile gpu"]


def test_the_index_refuses_a_named_object_with_a_profile_that_the_file_does_not_hold(tmp_path):
    """Stop the publish when a values file names a profile that none of its lists has."""
    registry = deepcopy(REGISTRY)
    registry["targets"] = ["values.yaml"]
    text = VALUES_TEXT.replace("ns1/cache svc", "ns1/cache svc,other")
    (tmp_path / "values.yaml").write_text(text)
    with pytest.raises(ValueError, match="values.yaml: StatefulSet ns1/cache"):
        consumer_index(registry, tmp_path)


def test_a_toml_hostname_list_in_configmap_text_counts():
    """Read the runner job affinity that Helm renders as TOML into a ConfigMap."""
    toml = (
        "[[runners.kubernetes.affinity.match_expressions]]\n"
        '  key = "kubernetes.io/hostname"\n'
        '  operator = "NotIn"\n'
        '  values = ["b.example", "a.example"] # node-exclusions-toml: svc\n'
    )
    settings = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": "runner-settings", "namespace": "ns1"},
        "data": {"config.template.toml": toml, "config.toml": "concurrent = 4\n"},
    }
    assert hostname_lists(settings) == [frozenset({"a.example", "b.example"})]
