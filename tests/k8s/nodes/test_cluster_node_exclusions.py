"""Exercise scoped rendering, registry validation, and review deadlines."""

import gzip
import json
import re
import subprocess
import tomllib
from copy import deepcopy
from datetime import date
from pathlib import Path, PurePosixPath

import pytest
import yaml
from k8s.nodes.cluster_node_exclusions import (
    MANIFEST,
    REGISTRY_PATH_ENV,
    ROOT,
    load_manifest,
    render,
    review,
    sync,
)

from tests.support.k8s_manifest_support import (
    assert_mounts_published_node_list,
    manifest_documents,
    manifest_resource,
    pod_spec_of,
    tracked_yaml_files,
)


def _node_profiles(data: dict, node: str) -> set[str]:
    return {name for name, nodes in data["profiles"].items() if node in nodes}


def test_checked_in_outputs_and_all_static_exclusions_are_managed():
    """Keep outputs in sync and every hostname NotIn list marked in a registry target.

    Task records under tmp/ keep Pods as the cluster rendered them, so the scan skips them.
    """
    data = load_manifest(MANIFEST)
    assert sync(data, ROOT, write=False) == []
    files = subprocess.check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "*.yaml",
            "*.yml",
            ":!tmp/**",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    for name in files:
        text = (ROOT / name).read_text()
        expressions = re.findall(
            r"key: kubernetes.io/hostname\s+operator: NotIn\s+([^\n]+)", text
        )
        for expression in expressions:
            assert "# node-exclusions:" in expression, name
            assert name in data["targets"]


def test_archive_heartbeat_releases_keep_other_workload_exclusions():
    """Give the archive heartbeat its own profiles, apart from the monitoring holds.

    A host can then leave the heartbeat profile and keep its monitoring holds, as
    ``starlightdtn108`` did until it left the registry on December 18.
    """
    data = load_manifest(MANIFEST)
    path = "k8s/monitoring/chirpstack-archive-deadman.yaml"
    assert "# node-exclusions: archive-heartbeat" in (ROOT / path).read_text()
    archive = _pod_affinity(path, "CronJob", "ihv-chirpstack-archive-deadman")
    profiles = data["profiles"]
    own = set(profiles["archive-heartbeat"]) | set(profiles["archive-deadman"])
    assert _required_hostname_exclusions(archive) == own

    retained_targets = (
        "k8s/monitoring/chirpstack-archive-backup-deadman.yaml",
        "k8s/monitoring/prometheus-email-bridge.yaml",
        "k8s/monitoring/cluster-node-review.yaml",
        "storage/k8s/chirpstack-archive-backup-east.yaml",
        "vision/cvat/k8s/cvat-postgres-tls-health.yaml",
        "vision/cvat/k8s/cvat-postgres-regional-replicas.yaml",
    )
    for target in retained_targets:
        source = (ROOT / target).read_text()
        assert "# node-exclusions: monitoring" in source


def test_december_3_probe_releases_keep_unprobed_holds():
    """Release the nodes the December 3 probes cleared, and keep holds they did not test."""
    data = load_manifest(MANIFEST)

    bridge = (ROOT / "k8s/monitoring/prometheus-email-bridge.yaml").read_text()
    for node in (
        "hcc-nrp-shor-c5834.unl.edu",
        "k8s-3090-01.usd.edu",
        "nautilus01.hsrn.nyu.edu",
        "pas.pitt.net.internet2.edu",
        "chi-dgx-node01.csuchico.edu",
    ):
        assert node not in data["nodes"]
        assert not _node_profiles(data, node)
        assert node not in bridge

    # Since the December 26 probes, patternlab keeps only the reference ingest hold.
    patternlab = "patternlab.calit2.optiputer.net"
    assert _node_profiles(data, patternlab) == {"reference-ingest"}
    prp_gpu_2 = _node_profiles(data, "prp-gpu-2.t2.ucsd.edu")
    assert {"cvat-tls-cephfs-health", "thingsboard-kafka", "core-services"} <= prp_gpu_2


def test_december_26_probes_trim_patternlab_to_reference_ingest():
    """Keep only the reference ingest hold of patternlab after its December 26 probes.

    On December 19 the node could not pull the failure runtime image, so it became Unusable.
    On December 26 pinned probes of both deadman CronJobs and the CVAT autoscaler pulled the
    image and ran there. The reference ingest CronJob writes to Qdrant and has no safe probe.
    """
    data = load_manifest(MANIFEST)
    node = "patternlab.calit2.optiputer.net"
    record = data["nodes"][node]
    assert record["classes"] == ["workload"]
    assert record["holds"] == ["reference-ingest"]
    assert "tmp/tasks/dev/node-review-1226/README.md" in record["evidence"]
    for path in (
        "k8s/monitoring/chirpstack-archive-deadman.yaml",
        "k8s/monitoring/chirpstack-archive-backup-deadman.yaml",
        "vision/cvat/k8s/cvat-import-worker-autoscaler.yaml",
        "k8s/monitoring/prometheus-email-bridge.yaml",
    ):
        assert node not in (ROOT / path).read_text()


def test_december_17_deadman_faults_hold_prp_gpu_2_again():
    """Hold prp-gpu-2 from the archive deadman Jobs after its two faults on December 17.

    The December 3 probe released it. On December 17 a Pod start fault at 03:02 UTC and a
    not-Ready period near 04:58 UTC each failed a deadman Job there, so both CronJobs avoid it.
    """
    data = load_manifest(MANIFEST)
    node = "prp-gpu-2.t2.ucsd.edu"
    assert "archive-deadman" in _node_profiles(data, node)
    assert "tmp/tasks/dev/alert-audit-1217/README.md" in data["nodes"][node]["evidence"]
    for name in ("chirpstack-archive-deadman.yaml", "chirpstack-archive-backup-deadman.yaml"):
        assert node in (ROOT / "k8s/monitoring" / name).read_text()


def test_december_9_review_releases_only_the_probed_profiles():
    """Release a profile only where its native copies started well within their deadlines.

    On December 9 the copies on ``k8s-3090-01``, ``hcc-nrp-sec-c1109``, and ``node-2-6``
    started in 5 to 19 seconds. ``hcc-nrp-sec-c1109`` had 15 not-Ready minutes in the 7 days to
    December 22, so it is Unstable now.
    """
    data = load_manifest(MANIFEST)

    for node in ("k8s-3090-01.clemson.edu", "node-2-6.sdsc.optiputer.net"):
        assert node not in data["nodes"]
        assert not _node_profiles(data, node)
    unstable = set(data["classes"]["unstable"]["avoided_by"])
    assert _node_profiles(data, "hcc-nrp-sec-c1109.unl.edu") == unstable


def test_december_16_review_releases_probed_and_west_only_profiles():
    """Release passed copies and autoscaler holds that its region selector already keeps.

    On December 16 the copies on ``gpn-fiona-mizzou-7`` and ``pas.hart2`` started in 14 to 72
    seconds. The CVAT autoscaler then selected us-west nodes only, so its holds on these
    us-central and us-east nodes had no effect. Since December 28 it can run in each North
    America region, but these nodes have held nothing since December 22, so no hold returns.
    Holds with no native copy stay. The CVAT TLS check stalled at container start on
    ``k8s-haosu-03`` and ``k8s-haosu-07``, so it gained both. The December 25 review released
    ``k8s-haosu-07`` after its TLS probes passed. On December 27 each pull of our images there
    stalled, so it came back as ``unusable``.
    """
    data = load_manifest(MANIFEST)

    # We released the last holds of pas.hart2 and pas.minn on December 22.
    for node in (
        "gpn-fiona-mizzou-7.rnet.missouri.edu",
        "pas.hart2.net.internet2.edu",
        "pas.minn.net.internet2.edu",
    ):
        assert node not in data["nodes"]
        assert not _node_profiles(data, node)

    tls = (ROOT / "vision/cvat/k8s/cvat-postgres-tls-health.yaml").read_text()
    assert "k8s-haosu-03.sdsc.optiputer.net" in data["profiles"]["cvat-tls-cephfs-health"]
    assert "k8s-haosu-03.sdsc.optiputer.net" in tls
    haosu07 = data["nodes"]["k8s-haosu-07.sdsc.optiputer.net"]
    assert (haosu07["last_reviewed"], haosu07["classes"]) == ("2026-12-27", ["unusable"])
    assert "holds" not in haosu07
    assert "k8s-haosu-07.sdsc.optiputer.net" in tls


def test_zookeeper_takes_the_broker_list():
    """Keep each ThingsBoard ZooKeeper member off the nodes that the Kafka brokers avoid.

    On December 27 member 0 moved from ``chi-dgx-node04`` to ``ry-gpu-08`` and then to
    ``k8s-haosu-07`` after node outages. Kafka avoided both, but ZooKeeper had no list.
    """
    data = load_manifest(MANIFEST)
    path = ROOT / "sensors/thingsboard/k8s/native/01-coordination.yaml"
    (zookeeper,) = [
        doc
        for doc in yaml.safe_load_all(path.read_text())
        if doc
        and doc["kind"] == "StatefulSet"
        and doc["metadata"]["name"] == "thingsboard-native-zookeeper"
    ]
    affinity = zookeeper["spec"]["template"]["spec"]["affinity"]["nodeAffinity"]
    (term,) = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    (expression,) = [
        item for item in term["matchExpressions"] if item["key"] == "kubernetes.io/hostname"
    ]
    assert expression["operator"] == "NotIn"
    assert expression["values"] == data["profiles"]["thingsboard-kafka"]
    assert {"ry-gpu-08.sdsc.optiputer.net", "k8s-haosu-07.sdsc.optiputer.net"} <= set(
        expression["values"]
    )
    assert "# node-exclusions: thingsboard-kafka" in path.read_text()


def test_december_8_flapping_node_leaves_the_minute_level_jobs():
    """Keep the alert email and CVAT autoscaler CronJobs off ``prp-gpu-2``.

    On December 8 the node went NotReady 10 times in 12 hours. Each failed run of both CronJobs
    ran there, and two alert email runs stayed Running after their work ended.
    """
    data = load_manifest(MANIFEST)
    node = "prp-gpu-2.t2.ucsd.edu"

    assert node in data["profiles"]["email-bridge"]
    assert node in data["profiles"]["cvat-autoscaler"]
    for target in (
        "k8s/monitoring/prometheus-email-bridge.yaml",
        "vision/cvat/k8s/cvat-import-worker-autoscaler.yaml",
    ):
        assert node in (ROOT / target).read_text(), target


def test_cvat_releases_keep_other_workload_exclusions():
    """Scope CVAT autoscaler releases to that profile and keep the other workload holds."""
    data = load_manifest(MANIFEST)
    autoscaler = (ROOT / "vision/cvat/k8s/cvat-import-worker-autoscaler.yaml").read_text()
    assert "# node-exclusions: cvat-autoscaler" in autoscaler

    # The September 29 release covered the CVAT autoscaler. On December 27 each pull of our
    # images on haosu-07 stalled, so the node is Unusable, and every profile avoids it again.
    haosu07 = "k8s-haosu-07.sdsc.optiputer.net"
    assert data["nodes"][haosu07]["classes"] == ["unusable"]
    assert haosu07 in data["profiles"]["cvat-autoscaler"]
    assert haosu07 in autoscaler


def test_minute_alert_senders_avoid_nodes_where_their_startup_stalled():
    """Keep alert senders and the CVAT TLS check off the hosts where their start stalled."""
    # The sync check above keeps each sender manifest in step with these profiles.
    data = load_manifest(MANIFEST)
    senders = {"archive-deadman", "email-bridge", "cvat-tls-cephfs-health", "map-tls-health"}
    # On December 25 haosu-07 left the registry after its TLS probes passed. On December 27
    # the pulls of the senders and TLS checks stalled there, so it is Unusable.
    haosu07 = "k8s-haosu-07.sdsc.optiputer.net"
    assert data["nodes"][haosu07]["classes"] == ["unusable"]
    assert senders <= _node_profiles(data, haosu07)
    # haosu-03 reported CPUFailed, so it is Unstable, which covers each sender.
    haosu03 = _node_profiles(data, "k8s-haosu-03.sdsc.optiputer.net")
    assert senders | {"cvat-autoscaler"} <= haosu03


def test_map_tls_check_avoids_the_haosu_hosts_where_its_start_stalled():
    """Keep the map PostGIS TLS check off the three haosu hosts where its start stalled.

    From December 12 to 16 its runs stalled at container start on ``k8s-haosu-03``, ``-12``,
    and ``-23``. All three are Unstable, ``-23`` since December 29, so the monitoring Jobs
    avoid them too. ``k8s-haosu-07`` had stalled the CVAT TLS check, and the December 25 review
    released it after its TLS probes passed.
    """
    data = load_manifest(MANIFEST)
    haosu = {f"k8s-haosu-{n}.sdsc.optiputer.net" for n in ("03", "12", "23")}
    tls_profile = set(data["profiles"]["map-tls-health"])
    assert set(data["profiles"]["monitoring"]) == tls_profile
    assert haosu <= tls_profile

    path = "map/k8s/postgis-tls-health.yaml"
    tls = _pod_affinity(path, "CronJob", "map-postgis-tls-health")
    assert _required_hostname_exclusions(tls) == tls_profile


def test_cvat_autoscaler_avoids_the_haosu_hosts_where_its_start_stalled():
    """Keep the CVAT import autoscaler off two haosu hosts where its Pods stalled at start.

    In the 7 days to December 16 it failed in 0.7 percent of runs on all nodes, but in 12 of
    59 runs on ``k8s-haosu-03``, 7 of 37 on ``-11``, and 5 of 11 on ``-23``. Each of these
    failed Pods waited in PodInitializing until the deadline. On December 23 three pinned
    copies passed on ``-11``, which left the profile. On ``-23`` the kubelet could not stop
    one copy's Pod sandbox, so it stays.
    """
    data = load_manifest(MANIFEST)
    haosu = {f"k8s-haosu-{n}.sdsc.optiputer.net" for n in ("03", "23")}
    profile = set(data["profiles"]["cvat-autoscaler"])
    assert haosu <= profile
    assert haosu <= set(data["nodes"])
    name = "cvat-import-worker-autoscaler"
    autoscaler = _pod_affinity(f"vision/cvat/k8s/{name}.yaml", "CronJob", name)
    assert _required_hostname_exclusions(autoscaler) == profile


def test_each_class_keeps_its_nodes_off_the_profiles_of_its_scope():
    """Keep each Unusable node off every profile, and a held node off its holds only."""
    data = load_manifest(MANIFEST)
    scopes = {name: spec["avoided_by"] for name, spec in data["classes"].items()}
    assert scopes["unusable"] == "all"
    for node, record in data["nodes"].items():
        wanted = set()
        for name in record["classes"]:
            scope = scopes[name]
            if scope == "all":
                wanted |= set(data["profiles"])
            elif scope == "holds":
                wanted |= set(record["holds"])
            else:
                wanted |= set(scope)
        assert _node_profiles(data, node) == wanted, node


def test_each_dagster_step_host_is_also_a_dagster_run_host():
    """Keep the ``dagster-steps`` hosts inside ``dagster-runs``.

    A media step Pod takes the ``dagster-runs`` list of the run launcher and its own
    ``dagster-steps`` list. dagster-k8s appends the two as separate node selector terms, and
    Kubernetes accepts a node that matches one term. So a step Pod avoids only the hosts that
    both lists hold. On January 2 the step Pods of run ``0eb0ef93`` had both terms.
    """
    profiles = load_manifest(MANIFEST)["profiles"]
    assert set(profiles["dagster-steps"]) <= set(profiles["dagster-runs"])


def _required_hostname_exclusions(affinity: dict) -> set[str]:
    terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    return {
        node
        for term in terms
        for expression in term["matchExpressions"]
        if expression["key"] == "kubernetes.io/hostname" and expression["operator"] == "NotIn"
        for node in expression["values"]
    }


def _pod_affinity(path: str, kind: str, name: str) -> dict:
    workload = manifest_resource(ROOT / path, kind, name)
    return pod_spec_of(workload)["affinity"]


def test_core_services_avoid_the_unstable_west_hosts():
    """Keep the services that restarted with an unstable node off that node.

    ``fiona8-1`` met the release rule on December 22, and ``bak-hpc2`` had no fault on record.
    """
    data = load_manifest(MANIFEST)
    assert "ucm-fiona01.ucmerced.edu" in data["profiles"]["core-services"]
    for released in ("fiona8-1.calit2.uci.edu", "bak-hpc2.csub.edu"):
        assert released not in data["nodes"]
    cvat = yaml.safe_load((ROOT / "vision/cvat/k8s/cvat-values.yaml").read_text())
    affinities = {
        "rule engine": _pod_affinity(
            "sensors/thingsboard/k8s/native/04-application.yaml",
            "Deployment",
            "thingsboard-native-rule-engine",
        ),
        "valkey": _pod_affinity(
            "sensors/thingsboard/k8s/native/01-coordination.yaml",
            "StatefulSet",
            "thingsboard-native-valkey-v3",
        ),
        "sensor ingestion": _pod_affinity(
            "ingestion/deploy/sensors/k8s/sensor-ingestion.yaml",
            "Deployment",
            "map-sensor-ingestion",
        ),
        "clickhouse": cvat["clickhouse"]["affinity"],
    }
    for workload, affinity in affinities.items():
        assert _required_hostname_exclusions(affinity) == set(
            data["profiles"]["core-services"]
        ), workload


def test_kafka_avoids_the_busy_host_where_broker_0_ran_throttled():
    """Keep Kafka off the busy SMT host where broker 0 ran 40% throttled on December 18."""
    data = load_manifest(MANIFEST)
    busy = "nautilus-it-cpu13.fullerton.edu"
    assert busy in data["profiles"]["thingsboard-kafka"]
    assert busy in data["nodes"]
    affinity = _pod_affinity(
        "sensors/thingsboard/k8s/native/02-kafka.yaml",
        "StatefulSet",
        "thingsboard-native-kafka",
    )
    assert busy in _required_hostname_exclusions(affinity)
    # The hold is for Kafka only. No other profile lists the node for this reason.
    assert [name for name, hosts in data["profiles"].items() if busy in hosts] == [
        "thingsboard-kafka"
    ]


def test_render_preserves_other_constraints_and_scopes():
    """Fill each marked list from its own profile, keep other values, and stay idempotent."""
    source = """matchExpressions:
  - key: kubernetes.io/hostname
    operator: NotIn
    values: # node-exclusions: cpu
      - old.example
  - key: nvidia.com/gpu.product
    operator: In
    values:
      - NVIDIA-A100
other:
  values: # node-exclusions: gpu
    - gpu.example
"""
    result = render(source, {"cpu": ["new.example"], "gpu": ["gpu.example"]})
    parsed = yaml.safe_load(result)
    assert parsed["matchExpressions"][0]["values"] == ["new.example"]
    assert parsed["matchExpressions"][1]["values"] == ["NVIDIA-A100"]
    assert parsed["other"]["values"] == ["gpu.example"]
    assert render(result, {"cpu": ["new.example"], "gpu": ["gpu.example"]}) == result


def test_empty_affinity_profiles_fail_before_emitting_invalid_kubernetes():
    """Reject an empty profile before it renders an empty YAML NotIn list."""
    source = "values: # node-exclusions: p\n  - node.example\n"
    with pytest.raises(ValueError, match="empty profile"):
        render(source, {"p": []})


def test_render_fills_toml_hostname_arrays_inside_runner_config():
    """Render a marked TOML string array inside an embedded config and stay idempotent."""
    source = """config: |
  [[match_expressions]]
    key = "kubernetes.io/hostname"
    operator = "NotIn"
    values = ["old.example"] # node-exclusions-toml: ci
"""
    profiles = {"ci": ["a.example", "b.example"]}
    result = render(source, profiles)
    config = tomllib.loads(yaml.safe_load(result)["config"])
    assert config["match_expressions"][0]["values"] == ["a.example", "b.example"]
    assert render(result, profiles) == result


def test_empty_toml_profiles_fail_before_emitting_an_empty_not_in():
    """Reject an empty profile before it renders an empty TOML NotIn array."""
    source = 'values = ["node.example"] # node-exclusions-toml: p\n'
    with pytest.raises(ValueError, match="empty profile"):
        render(source, {"p": []})


def test_review_is_due_on_deadline_and_never_mutates_policy():
    """Report a node as due on and after its review date, and never change the profiles."""
    data = load_manifest(MANIFEST)
    original = deepcopy(data)
    first = next(iter(data["nodes"]))
    data["nodes"] = {first: {**data["nodes"][first], "review_due": "2026-10-01"}}
    assert review(data, date(2026, 9, 30))["due"] == []
    report = review(data, date(2026, 10, 1))
    assert report["due"][0]["hostname"] == first
    assert report["due"][0]["profiles"]
    assert data["profiles"] == original["profiles"]
    assert review(data, date(2026, 10, 2))["due"]


@pytest.mark.parametrize(
    "fault",
    ["unknown", "duplicate", "window", "path", "evidence", "empty", "hostname", "profile"],
)
def test_invalid_registry_fails_closed(tmp_path: Path, fault: str):
    """Refuse to load a registry that breaks any node, profile, window, or target rule.

    The faults apply to the lists that a registry without classes holds. The class tests
    cover a registry with classes, whose classes give the lists.
    """
    data = load_manifest(MANIFEST)
    del data["classes"]
    for record in data["nodes"].values():
        record.pop("classes", None)
        record.pop("holds", None)
    profile = next(iter(data["profiles"]))
    node = data["profiles"][profile][0]
    if fault == "unknown":
        del data["nodes"][node]
    elif fault == "duplicate":
        data["profiles"][profile].append(node)
    elif fault == "window":
        data["nodes"][node].update(last_reviewed="2026-01-01", review_due="2026-12-31")
    elif fault == "empty":
        data["profiles"]["empty"] = []
    elif fault == "path":
        data["targets"].append("../outside.yaml")
    elif fault == "hostname":
        data["profiles"][profile].append("Upper.example")
        data["nodes"]["Upper.example"] = data["nodes"][node]
    elif fault == "profile":
        data["profiles"]["bad profile"] = [node]
    else:
        data["nodes"][node]["evidence"] = []
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_manifest(path)


def test_check_detects_drift_and_sync_repairs_it(tmp_path: Path):
    """Report a drifted target without a write in check mode, and repair it in write mode."""
    target = tmp_path / "pod.yaml"
    target.write_text("values: # node-exclusions: p\n  - stale.example\n")
    data = {"targets": ["pod.yaml"], "profiles": {"p": ["current.example"]}}
    assert sync(data, tmp_path, write=False) == ["pod.yaml"]
    assert "stale.example" in target.read_text()
    assert sync(data, tmp_path, write=True) == ["pod.yaml"]
    assert sync(data, tmp_path, write=False) == []


def _class_registry() -> dict:
    """Return a small valid registry whose node classes give its profile lists."""
    record = {
        "reason": "Test record.",
        "evidence": ["tests/k8s/nodes/test_cluster_node_exclusions.py"],
        "last_reviewed": "2026-12-22",
        "review_due": "2027-01-21",
    }
    return {
        "schema_version": 1,
        "owner": "test",
        "review_interval_days": 30,
        "classes": {
            "unusable": {"description": "Kept off every profile.", "avoided_by": "all"},
            "unstable": {"description": "Kept off services.", "avoided_by": ["services"]},
            "workload": {"description": "Kept off its holds.", "avoided_by": "holds"},
        },
        "profiles": {
            "services": ["old.example", "broken.example"],
            "work": ["broken.example"],
        },
        "nodes": {
            "broken.example": {**record, "classes": ["unusable"]},
            "flaky.example": {**record, "classes": ["unstable"]},
            "kafka.example": {**record, "classes": ["workload"], "holds": ["work"]},
        },
        "targets": ["pod.yaml"],
    }


def test_node_classes_give_each_profile_and_keep_the_order_of_its_current_hosts(
    tmp_path: Path,
):
    """Put an Unusable node in every profile, and a held node only in its holds.

    A host that stays keeps its place, a new host follows in name order, and a host without
    a class leaves. The order of a list is in each manifest, so a reorder restarts Pods.
    """
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(_class_registry()))

    assert load_manifest(path)["profiles"] == {
        "services": ["broken.example", "flaky.example"],
        "work": ["broken.example", "kafka.example"],
    }


def test_sync_writes_the_class_lists_to_the_registry_and_its_targets(tmp_path: Path):
    """Report a registry list that differs from its classes, and repair it in write mode."""
    registry = tmp_path / "k8s/config/cluster-node-exclusions.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(json.dumps(_class_registry()))
    target = tmp_path / "pod.yaml"
    target.write_text("values: # node-exclusions: services\n  - old.example\n")
    data = load_manifest(registry)

    assert sync(data, tmp_path, write=False, manifest=registry) == [
        "k8s/config/cluster-node-exclusions.json",
        "pod.yaml",
    ]
    assert sync(data, tmp_path, write=True, manifest=registry) == [
        "k8s/config/cluster-node-exclusions.json",
        "pod.yaml",
    ]
    assert json.loads(registry.read_text())["profiles"] == data["profiles"]
    assert "flaky.example" in target.read_text()
    assert sync(load_manifest(registry), tmp_path, write=False, manifest=registry) == []
    archive = tmp_path / "registry.json.gz"
    archive.write_bytes(gzip.compress(registry.read_bytes()))
    assert sync(load_manifest(archive), tmp_path, write=False, manifest=archive) == []
    with pytest.raises(ValueError, match="archive"):
        sync(data, tmp_path, write=True, manifest=archive)


@pytest.mark.parametrize(
    "fault",
    ["unknown-class", "no-classes", "no-holds", "extra-holds", "holds-profile", "scope"],
)
def test_invalid_node_classes_fail_closed(tmp_path: Path, fault: str):
    """Refuse a class, hold, or class scope that does not name a known class or profile."""
    data = _class_registry()
    if fault == "unknown-class":
        data["nodes"]["flaky.example"]["classes"] = ["slow"]
    elif fault == "no-classes":
        del data["nodes"]["flaky.example"]["classes"]
    elif fault == "no-holds":
        del data["nodes"]["kafka.example"]["holds"]
    elif fault == "extra-holds":
        data["nodes"]["flaky.example"]["holds"] = ["work"]
    elif fault == "holds-profile":
        data["nodes"]["kafka.example"]["holds"] = ["kafka"]
    else:
        data["classes"]["unstable"]["avoided_by"] = ["database"]
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_manifest(path)


def test_review_cli_exit_status_and_cronjob_contract(tmp_path):
    """Exit 1 on due reviews, and give the weekly CronJob the published gzip registry."""
    archive = tmp_path / "cluster-node-exclusions.json.gz"
    archive.write_bytes(gzip.compress(MANIFEST.read_bytes()))
    for registry in ([], ["--manifest", str(archive)]):
        result = subprocess.run(
            [
                "python3",
                str(ROOT / "k8s/nodes/cluster_node_exclusions.py"),
                "review",
                "--as-of",
                "9999-12-31",
                *registry,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 1
        assert json.loads(result.stdout)["due"]
    cronjob = manifest_resource(
        ROOT / "k8s/monitoring/cluster-node-review.yaml", "CronJob", "ihv-cluster-node-review"
    )
    assert cronjob["spec"]["schedule"] == "0 16 * * 1"
    pod = pod_spec_of(cronjob)
    assert "initContainers" not in pod
    review = pod["containers"][0]
    assert review["name"] == "review"
    assert review["command"][-2:] == [
        "--manifest",
        "/registry/cluster-node-exclusions.json.gz",
    ]


def test_only_the_drift_container_reads_the_cluster_and_only_what_the_index_names():
    """Give the drift report a read-only token for the kinds and namespaces of our consumers.

    The Pod mounts no default token. The drift container alone mounts a projected token. Each
    namespace with a consumer has a Role that may only get its consumers, by kind and name.
    """
    from k8s.nodes.live_drift import PLURALS, consumer_index

    path = ROOT / "k8s/monitoring/cluster-node-review.yaml"
    pod = pod_spec_of(manifest_resource(path, "CronJob", "ihv-cluster-node-review"))
    assert pod["automountServiceAccountToken"] is False
    assert pod["serviceAccountName"] == "ihv-cluster-node-review"
    token_volumes = {v["name"] for v in pod["volumes"] if "projected" in v}
    mounts = {
        container["name"]: {m["name"] for m in container["volumeMounts"]}
        for container in pod["containers"]
    }
    assert {name for name, used in mounts.items() if used & token_volumes} == {"drift"}
    (drift,) = [c for c in pod["containers"] if c["name"] == "drift"]
    assert drift["command"][-4:] == [
        "--manifest",
        "/registry/cluster-node-exclusions.json.gz",
        "--consumers",
        "/registry/cluster-node-consumers.json.gz",
    ]

    index = consumer_index(load_manifest(MANIFEST), ROOT)
    needed: dict[str, set[tuple[str, str, str]]] = {}
    for entry in index["consumers"]:
        group = entry["apiVersion"].rpartition("/")[0]
        needed.setdefault(entry["namespace"], set()).add(
            (group, PLURALS[entry["kind"]], entry["name"])
        )
    granted: dict[str, set[tuple[str, str, str]]] = {}
    for role in [d for d in manifest_documents(path) if d["kind"] == "Role"]:
        rules = granted.setdefault(role["metadata"]["namespace"], set())
        for rule in role["rules"]:
            assert rule["verbs"] == ["get"]
            for group in rule["apiGroups"]:
                for resource in rule["resources"]:
                    for name in rule["resourceNames"]:
                        rules.add((group, resource, name))
    assert granted == needed
    bindings = [d for d in manifest_documents(path) if d["kind"] == "RoleBinding"]
    assert {b["metadata"]["namespace"] for b in bindings} == set(needed)
    for binding in bindings:
        assert binding["subjects"] == [
            {
                "kind": "ServiceAccount",
                "name": "ihv-cluster-node-review",
                "namespace": "nrp-thingsboard",
            }
        ]


def _registry_pods():
    """Find Pod templates that reference either the registry claim or the placement path."""
    for name in tracked_yaml_files():
        text = (ROOT / name).read_text()
        if REGISTRY_PATH_ENV not in text and "ihv-node-exclusions" not in text:
            continue
        for document in manifest_documents(ROOT / name):
            try:
                pod = pod_spec_of(document)
            except (KeyError, TypeError):
                continue
            yield document, pod


def _registry_mounts(pod):
    """Find readers of the whole registry directory and check both read-only flags."""
    sources = {volume["name"]: volume for volume in pod.get("volumes", [])}
    for container in [*pod.get("initContainers", []), *pod["containers"]]:
        for mount in container.get("volumeMounts", []):
            source = sources[mount["name"]]
            assert source.get("configMap", {}).get("name") != "ihv-node-exclusions"
            claim = source.get("persistentVolumeClaim", {})
            if claim.get("claimName") != "ihv-node-exclusions":
                continue
            assert claim["readOnly"] is True
            assert mount["readOnly"] is True
            assert "subPath" not in mount and "subPathExpr" not in mount
            yield container["name"], mount["mountPath"]


def test_we_publish_the_list_to_each_namespace_whose_pods_mount_it():
    """Publish both archives to each namespace and mount the whole directory read-only."""
    script = (ROOT / "k8s/nodes/publish_node_exclusions.sh").read_text()
    published = set(re.search(r"(?m)^namespaces=\(([^)]*)\)$", script)[1].split())
    consumers = set()
    registry_readers = set()
    for document, pod in _registry_pods():
        for container, path in _registry_mounts(pod):
            consumers.add(document["metadata"]["namespace"])
            if path == "/registry":
                registry_readers.add((document["metadata"]["name"], container))
    assert registry_readers == {
        ("ihv-cluster-node-review", "review"),
        ("ihv-cluster-node-review", "drift"),
        ("map-dagster-restart", "safe-restart"),
        ("jhub-hub-restart", "safe-restart"),
        ("jhub-proxy-restart", "rollout-restart"),
        ("ihv-purpleair-sync-restart", "rollout-restart"),
    }
    assert consumers == published == {"ihv-cenic", "nrp-thingsboard"}
    assert "cluster-node-exclusions.json.gz" in script
    assert "cluster-node-consumers.json.gz" in script


def test_each_pod_that_places_jobs_reads_the_published_list_from_its_claim():
    """Each container that names the published list mounts it, and no image carries a copy.

    The Dagster webserver and daemon and the semantic launcher place Jobs at run time. Their
    placement stops when the file is missing, so the reader list is fixed here: a manifest
    that drops the variable fails this test before a Pod fails to place a Job. No image
    source list stages the registry file, so a missing mount cannot fall back to an old
    copy. The Dagster run Pods get the same mount from the Dagster run launcher settings,
    which tests/ingestion/dagster checks.
    """
    readers = set()
    for document, pod in _registry_pods():
        claims = {
            volume["name"]: volume.get("persistentVolumeClaim")
            for volume in pod.get("volumes", [])
        }
        for container in [*pod.get("initContainers", []), *pod["containers"]]:
            env = {item["name"]: item.get("value") for item in container.get("env", [])}
            if REGISTRY_PATH_ENV in env:
                assert_mounts_published_node_list(env, container["volumeMounts"], claims)
                readers.add((document["kind"], document["metadata"]["name"]))
    assert readers == {
        ("Deployment", "cvat-semantic-launcher"),
        ("Deployment", "map-dagster-daemon"),
        ("Deployment", "map-dagster-webserver"),
    }

    registry = PurePosixPath(MANIFEST.relative_to(ROOT).as_posix())
    lists = subprocess.check_output(
        ["git", "ls-files", "*sources.list"], cwd=ROOT, text=True
    ).splitlines()
    assert lists
    assert [
        (name, entry)
        for name in lists
        for entry in (ROOT / name).read_text().split()
        if registry.is_relative_to(entry.rstrip("/"))
    ] == []


def _capability_node(name, *, resources=None, labels=None, ready=True, cordoned=False):
    return {
        "metadata": {"name": name, "labels": labels or {}},
        "spec": {"unschedulable": True} if cordoned else {},
        "status": {
            "allocatable": {"cpu": "16", **(resources or {})},
            "conditions": [{"type": "Ready", "status": "True" if ready else "False"}],
        },
    }


def test_cpu_placement_excludes_accelerator_hosts_and_retains_shared_health_policy():
    """Pool CPU work on ready hosts with no accelerator and keep the health exclusions."""
    from k8s.nodes.cluster_node_exclusions import constrain_cpu_job_nodes

    excluded = load_manifest(MANIFEST)["profiles"]["dagster-runs"][0]
    nodes = [
        _capability_node("cpu.example"),
        _capability_node(excluded),
        _capability_node("nvidia.example", resources={"nvidia.com/gpu": "2"}),
        _capability_node("unhealthy-gpu.example", resources={"nvidia.com/gpu": "0"}),
        _capability_node("amd.example", resources={"amd.com/gpu": "1"}),
        _capability_node("labelled.example", labels={"nvidia.com/gpu.present": "true"}),
        _capability_node("down.example", ready=False),
        _capability_node("cordoned.example", cordoned=True),
    ]
    job = {
        "kind": "Job",
        "spec": {
            "template": {
                "spec": {
                    "nodeSelector": {"topology.kubernetes.io/region": "us-west"},
                    "containers": [
                        {
                            "name": "stage",
                            "resources": {"requests": {"cpu": "2", "nvidia.com/gpu": "0"}},
                        }
                    ],
                }
            }
        },
    }
    original = deepcopy(job)
    result = constrain_cpu_job_nodes(job, profiles=["dagster-runs"], node_inventory=nodes)
    pod = pod_spec_of(result)
    terms = pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    assert {
        tuple(e["values"]) for e in terms[0]["matchExpressions"] if e["operator"] == "In"
    } == {("cpu.example",)}
    assert any(
        e["operator"] == "NotIn" and excluded in e["values"]
        for e in terms[0]["matchExpressions"]
    )
    assert pod["nodeSelector"] == pod_spec_of(original)["nodeSelector"]
    assert job == original


@pytest.mark.parametrize(
    "resource",
    ["nvidia.com/gpu", "nvidia.com/mig-1g.5gb", "amd.com/gpu", "gpu.intel.com/i915"],
)
@pytest.mark.parametrize("container_key", ["containers", "initContainers"])
def test_cpu_placement_rejects_accelerator_reservations(resource, container_key):
    """Reject CPU placement for a Job that reserves any accelerator in any container."""
    from k8s.nodes.cluster_node_exclusions import constrain_cpu_job_nodes

    job = {
        "kind": "Job",
        "spec": {
            "template": {
                "spec": {
                    container_key: [{"resources": {"limits": {resource: "1"}}}],
                }
            }
        },
    }
    with pytest.raises(ValueError, match="accelerator"):
        constrain_cpu_job_nodes(
            job, profiles=["dagster-runs"], node_inventory=[_capability_node("cpu.example")]
        )


def test_discovery_skips_hosts_that_are_not_ready_or_are_cordoned():
    """Offer only Ready hosts that accept new Pods, as CPU placement does."""
    from k8s.nodes.cluster_node_exclusions import discover_nodes

    nodes = [
        _capability_node("ready.example"),
        _capability_node("down.example", ready=False),
        _capability_node("cordoned.example", cordoned=True),
    ]
    assert discover_nodes(nodes, profiles=["dagster-runs"]) == ["ready.example"]


def test_placement_rejects_an_invalid_avoid_hostname():
    """Refuse a run-local avoid host that is not a lowercase hostname."""
    from k8s.nodes.cluster_node_exclusions import constrain_job_nodes

    job = {"kind": "Job", "spec": {"template": {"spec": {"containers": []}}}}
    with pytest.raises(ValueError, match="Invalid hostname"):
        constrain_job_nodes(job, profiles=["dagster-runs"], avoid_nodes=["Upper.example"])


def test_cpu_placement_fails_closed_without_cpu_capacity():
    """Reject CPU placement when no ready host without accelerators is in the inventory."""
    from k8s.nodes.cluster_node_exclusions import constrain_cpu_job_nodes

    job = {"kind": "Job", "spec": {"template": {"spec": {"containers": []}}}}
    with pytest.raises(ValueError, match="CPU-only"):
        constrain_cpu_job_nodes(
            job,
            profiles=["dagster-runs"],
            node_inventory=[
                _capability_node("gpu.example", resources={"nvidia.com/gpu": "8"})
            ],
        )


def test_cpu_placement_rejects_dynamic_device_claims():
    """Reject CPU placement for a Job whose container makes a dynamic resource claim."""
    from k8s.nodes.cluster_node_exclusions import constrain_cpu_job_nodes

    job = {
        "kind": "Job",
        "spec": {
            "template": {
                "spec": {
                    "containers": [{"resources": {"claims": [{"name": "device"}]}}],
                }
            }
        },
    }
    with pytest.raises(ValueError, match="accelerator"):
        constrain_cpu_job_nodes(job, profiles=["dagster-runs"], node_inventory=[])


def test_cpu_placement_requires_a_job():
    """Reject CPU placement for any object that is not a Job."""
    from k8s.nodes.cluster_node_exclusions import constrain_cpu_job_nodes

    with pytest.raises(ValueError, match="requires a Job"):
        constrain_cpu_job_nodes(
            {"kind": "Deployment"}, profiles=["dagster-runs"], node_inventory=[]
        )


def test_regional_copies_avoid_the_unstable_west_hosts():
    """Keep the 12-hour regional S3 copies off the West hosts that restart often.

    On December 4 the East copy lost its Pod when `ucm-fiona01` went NotReady.
    """
    data = load_manifest(MANIFEST)
    path = "storage/k8s/regional-s3-artifacts.yaml"
    assert path in data["targets"]
    documents = manifest_documents(ROOT / path)
    cronjobs = [doc for doc in documents if doc["kind"] == "CronJob"]
    assert {cronjob["metadata"]["name"] for cronjob in cronjobs} == {
        "regional-s3-artifacts-central",
        "regional-s3-artifacts-east",
    }
    for cronjob in cronjobs:
        affinity = pod_spec_of(cronjob)["affinity"]
        assert _required_hostname_exclusions(affinity) == set(
            data["profiles"]["core-services"]
        ), cronjob["metadata"]["name"]
