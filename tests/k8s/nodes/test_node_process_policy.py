"""Verify process scope and capability parity across shared placement entrypoints."""

from copy import deepcopy
import json
import subprocess
import sys

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, constrain_job_nodes, load_manifest
from tests.support.k8s_manifest_support import pod_spec_of


@pytest.fixture
def registry(tmp_path):
    """Keep existing exclusions while adding one independently scoped runtime contract."""
    data = load_manifest(MANIFEST)
    data["process_policies"] = {
        "cuda-worker": {
            "profiles": ["dagster-runs"],
            "requirements": [
                {
                    "capability": "cuda-driver",
                    "selector": {"key": "driver-major", "operator": "Gt", "values": ["569"]},
                    "reason": "The runtime requires driver major 570 or newer.",
                    "evidence": ["tests/fixtures/runtime-contract"],
                    "last_reviewed": "2026-11-14",
                    "review_due": "2026-11-21",
                }
            ],
            "exclusions": [
                {
                    "hostname": "scoped.example",
                    "kind": "compatibility",
                    "reason": "This runtime fails its native qualification.",
                    "evidence": ["tests/fixtures/runtime-qualification"],
                    "last_reviewed": "2026-11-14",
                    "review_due": "2026-11-21",
                }
            ],
        }
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data))
    return path


def job():
    """Use two affinity alternatives so added constraints must cover both."""
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "spec": {
            "template": {
                "spec": {
                    "affinity": {
                        "nodeAffinity": {
                            "requiredDuringSchedulingIgnoredDuringExecution": {
                                "nodeSelectorTerms": [
                                    {
                                        "matchExpressions": [
                                            {"key": "zone", "operator": "Exists"}
                                        ]
                                    },
                                    {
                                        "matchFields": [
                                            {
                                                "key": "metadata.name",
                                                "operator": "In",
                                                "values": ["good.example"],
                                            }
                                        ]
                                    },
                                ]
                            }
                        }
                    }
                }
            }
        },
    }


def inventory(data):
    """Provide ready, incompatible, excluded and unready hosts with independent labels."""
    names = [
        "good.example",
        "old.example",
        "missing.example",
        "scoped.example",
        "down.example",
        data["profiles"]["dagster-runs"][0],
    ]
    return {
        "items": [
            {
                "metadata": {
                    "name": name,
                    "labels": {}
                    if name == "missing.example"
                    else {"driver-major": "560" if name == "old.example" else "570"},
                },
                "status": {
                    "conditions": [
                        {
                            "type": "Ready",
                            "status": "False" if name == "down.example" else "True",
                        }
                    ]
                },
            }
            for name in names
        ]
    }


def cli(registry, *args, payload):
    """Run the maintained shared CLI with explicit inventory or manifest input."""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "k8s.nodes.cluster_node_exclusions",
            *args,
            "--manifest",
            str(registry),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_process_placement_preserves_other_processes_and_all_affinity_alternatives(registry):
    """A runtime incompatibility blocks its process without becoming a global fault."""
    original = job()
    before = deepcopy(original)
    plain = constrain_job_nodes(original, profiles=["dagster-runs"], registry_path=registry)
    scoped = constrain_job_nodes(
        original, profiles=["dagster-runs"], process="cuda-worker", registry_path=registry
    )
    assert original == before

    def terms(j):
        return pod_spec_of(j)["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"]

    for term in terms(plain):
        assert all(
            "scoped.example" not in e.get("values", []) for e in term["matchExpressions"]
        )
    for term in terms(scoped):
        assert any(
            e["operator"] == "NotIn" and "scoped.example" in e["values"]
            for e in term["matchExpressions"]
        )
        assert {"key": "driver-major", "operator": "Gt", "values": ["569"]} in term[
            "matchExpressions"
        ]


def test_discovery_and_preflight_use_the_worker_capability_contract(registry):
    """Discovery and preflight reject old drivers, absent labels, faults and unready hosts."""
    nodes = inventory(load_manifest(registry))
    result = cli(
        registry,
        "discover",
        "--profiles",
        "dagster-runs",
        "--process",
        "cuda-worker",
        payload=nodes,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["eligible_nodes"] == ["good.example"]
    for name in ["good.example", "old.example", "missing.example", "scoped.example"]:
        result = cli(
            registry, "preflight", "--process", "cuda-worker", "--node", name, payload=nodes
        )
        assert result.returncode == (0 if name == "good.example" else 1), result.stderr
        assert json.loads(result.stdout)["eligible"] is (name == "good.example")


@pytest.mark.parametrize(
    "fault",
    ["unknown-process", "wrong-profile", "operator", "numeric", "evidence", "review", "kind"],
)
def test_invalid_process_policy_fails_closed(registry, fault):
    """Unknown scope and malformed capability evidence cannot produce placement."""
    data = json.loads(registry.read_text())
    policy = data["process_policies"]["cuda-worker"]
    requirement = policy["requirements"][0]
    process = "cuda-worker"
    profiles = ["dagster-runs"]
    if fault == "unknown-process":
        process = "typo"
    elif fault == "wrong-profile":
        profiles = ["monitoring"]
    elif fault == "operator":
        requirement["selector"]["operator"] = "Maybe"
    elif fault == "numeric":
        requirement["selector"]["values"] = ["not-a-version"]
    elif fault == "evidence":
        requirement["evidence"] = []
    elif fault == "review":
        requirement["review_due"] = "2026-11-13"
    else:
        policy["exclusions"][0]["kind"] = "unknown"
    registry.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        constrain_job_nodes(job(), profiles=profiles, process=process, registry_path=registry)


@pytest.mark.parametrize(
    ("selector", "labels", "expected"),
    [
        ({"key": "x", "operator": "In", "values": ["yes"]}, {"x": "yes"}, True),
        ({"key": "x", "operator": "In", "values": ["yes"]}, {}, False),
        ({"key": "x", "operator": "NotIn", "values": ["no"]}, {}, True),
        ({"key": "x", "operator": "NotIn", "values": ["no"]}, {"x": "no"}, False),
        ({"key": "x", "operator": "Exists", "values": []}, {"x": ""}, True),
        ({"key": "x", "operator": "Exists", "values": []}, {}, False),
        ({"key": "x", "operator": "DoesNotExist", "values": []}, {}, True),
        ({"key": "x", "operator": "DoesNotExist", "values": []}, {"x": ""}, False),
        ({"key": "x", "operator": "Gt", "values": ["570"]}, {"x": "570"}, False),
        ({"key": "x", "operator": "Gt", "values": ["570"]}, {"x": "571"}, True),
        ({"key": "x", "operator": "Lt", "values": ["570"]}, {"x": "569"}, True),
        ({"key": "x", "operator": "Lt", "values": ["570"]}, {"x": "570"}, False),
        ({"key": "x", "operator": "Lt", "values": ["570"]}, {"x": "invalid"}, False),
        (
            {"key": "x", "operator": "Gt", "values": ["570"]},
            {"x": "9223372036854775808"},
            False,
        ),
        (
            {"key": "x", "operator": "Lt", "values": ["570"]},
            {"x": "-9223372036854775809"},
            False,
        ),
    ],
)
def test_capability_discovery_matches_scheduling_expressions(
    registry, selector, labels, expected
):
    """Kubernetes label operators retain their missing-label and integer semantics."""
    from k8s.nodes.cluster_node_exclusions import discover_nodes

    data = json.loads(registry.read_text())
    data["process_policies"]["cuda-worker"]["requirements"][0]["selector"] = selector
    registry.write_text(json.dumps(data))
    nodes = [
        {
            "metadata": {"name": "probe.example", "labels": labels},
            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
        }
    ]
    assert (
        bool(
            discover_nodes(
                nodes, profiles=["dagster-runs"], process="cuda-worker", registry_path=registry
            )
        )
        is expected
    )


def test_due_process_reviews_retain_scope_and_never_release_placement(registry):
    """Expired fault and compatibility evidence stays active and appears in review output."""
    from datetime import date
    from k8s.nodes.cluster_node_exclusions import review

    data = load_manifest(registry)
    data["process_policies"]["cuda-worker"]["exclusions"][0]["kind"] = "fault"
    registry.write_text(json.dumps(data))
    report = review(load_manifest(registry), date(2026, 11, 21))
    assert len(report["process_due"]) == 2
    assert all(rule["process"] == "cuda-worker" for rule in report["process_due"])
    assert all(rule["profiles"] == ["dagster-runs"] for rule in report["process_due"])
    constrained = constrain_job_nodes(
        job(), profiles=["dagster-runs"], process="cuda-worker", registry_path=registry
    )
    assert "scoped.example" in json.dumps(constrained)


@pytest.mark.parametrize(
    "gpu_resource",
    ["nvidia.com/gpu", "nvidia.com/h100", "nvidia.com/a100", "nvidia.com/rtx8000"],
)
@pytest.mark.parametrize("container_kind", ["containers", "initContainers"])
@pytest.mark.parametrize("resource_kind", ["requests", "limits"])
@pytest.mark.parametrize("gpus", [0, 1])
def test_gpu_conditional_policy_uses_actual_reservations(
    registry, container_kind, resource_kind, gpus, gpu_resource
):
    """Apply GPU scope to init and limit-only reservations while preserving CPU scope."""
    original = job()
    pod_spec_of(original)[container_kind] = [
        {"resources": {resource_kind: {gpu_resource: str(gpus)}}}
    ]
    result = constrain_job_nodes(
        original,
        profiles=["dagster-runs"],
        eligible_nodes=["scoped.example", "good.example"],
        gpu_process="cuda-worker",
        registry_path=registry,
    )
    terms = pod_spec_of(result)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    for term in terms:
        rules = term["matchExpressions"]
        pool = next(rule["values"] for rule in rules if rule["operator"] == "In")
        assert ("scoped.example" in pool) == (gpus == 0)
        assert any(rule["key"] == "driver-major" for rule in rules) == bool(gpus)


@pytest.mark.parametrize("gpus", [0, 1])
def test_a_bare_pod_that_reserves_a_gpu_gets_the_gpu_process_rules(registry, gpus):
    """A Pod outside a Job gets the GPU scope only when it reserves a GPU, as a Job does."""
    pod = {"kind": "Pod", "spec": deepcopy(pod_spec_of(job()))}
    pod["spec"]["containers"] = [{"resources": {"limits": {"nvidia.com/gpu": str(gpus)}}}]
    result = constrain_job_nodes(
        pod,
        profiles=["dagster-runs"],
        eligible_nodes=["scoped.example", "good.example"],
        gpu_process="cuda-worker",
        registry_path=registry,
    )
    terms = result["spec"]["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    for term in terms:
        rules = term["matchExpressions"]
        assert any(rule["key"] == "driver-major" for rule in rules) == bool(gpus)


def capacity_registry(registry):
    """Add a measured training limit beside the unscoped compatibility rule."""
    data = json.loads(registry.read_text())
    policy = data["process_policies"]["cuda-worker"]
    policy["phases"] = ["train", "evaluation"]
    policy["exclusions"].append(
        {
            "hostname": "small.example",
            "kind": "capacity",
            "phases": ["train"],
            "needs": {"gpu_memory_gib": 24, "runtime_minutes": 45},
            "reason": "The 11 GB card runs out of memory during training densification.",
            "evidence": ["tests/fixtures/densification-oom"],
            "last_reviewed": "2026-11-14",
            "review_due": "2026-11-21",
        }
    )
    registry.write_text(json.dumps(data))
    return registry


def excluded_hosts(result):
    """Collect every hostname that a constrained Job keeps out of each affinity term."""
    terms = pod_spec_of(result)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    return [
        {
            host
            for e in term["matchExpressions"]
            if e["operator"] == "NotIn"
            for host in e["values"]
        }
        for term in terms
    ]


@pytest.mark.parametrize(
    ("phase", "small_excluded"), [("train", True), ("evaluation", False), (None, True)]
)
def test_capacity_limit_excludes_only_its_phase(registry, phase, small_excluded):
    """A training memory limit keeps evaluation placement; an unnamed phase stays strict."""
    capacity_registry(registry)
    result = constrain_job_nodes(
        job(),
        profiles=["dagster-runs"],
        process="cuda-worker",
        phase=phase,
        registry_path=registry,
    )
    for hosts in excluded_hosts(result):
        assert "scoped.example" in hosts
        assert ("small.example" in hosts) is small_excluded


def test_gpu_free_job_ignores_process_phase(registry):
    """A Job without a GPU reservation keeps only its profile exclusions."""
    capacity_registry(registry)
    result = constrain_job_nodes(
        job(),
        profiles=["dagster-runs"],
        gpu_process="cuda-worker",
        phase="train",
        registry_path=registry,
    )
    for hosts in excluded_hosts(result):
        assert not {"small.example", "scoped.example"} & hosts


@pytest.mark.parametrize(
    "fault",
    [
        "unknown-phase",
        "phase-without-process",
        "undeclared-rule-phase",
        "empty-rule-phases",
        "duplicate-policy-phase",
        "capacity-without-phases",
        "capacity-without-needs",
        "capacity-without-runtime",
        "capacity-without-memory",
        "unknown-need",
        "negative-need",
        "boolean-need",
    ],
)
def test_invalid_phase_or_capacity_record_fails_closed(registry, fault):
    """Phase scope and capacity needs must be complete before they change placement."""
    capacity_registry(registry)
    data = json.loads(registry.read_text())
    policy = data["process_policies"]["cuda-worker"]
    capacity = policy["exclusions"][1]
    process, phase = "cuda-worker", "train"
    if fault == "unknown-phase":
        phase = "export"
    elif fault == "phase-without-process":
        process = None
    elif fault == "undeclared-rule-phase":
        capacity["phases"] = ["export"]
    elif fault == "empty-rule-phases":
        capacity["phases"] = []
    elif fault == "duplicate-policy-phase":
        policy["phases"] = ["train", "train"]
    elif fault == "capacity-without-phases":
        del capacity["phases"]
    elif fault == "capacity-without-needs":
        del capacity["needs"]
    elif fault == "capacity-without-runtime":
        del capacity["needs"]["runtime_minutes"]
    elif fault == "capacity-without-memory":
        del capacity["needs"]["gpu_memory_gib"]
    elif fault == "unknown-need":
        capacity["needs"]["disk_gib"] = 10
    elif fault == "negative-need":
        capacity["needs"]["gpu_memory_gib"] = -1
    else:
        capacity["needs"]["runtime_minutes"] = True
    registry.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        constrain_job_nodes(
            job(),
            profiles=["dagster-runs"],
            process=process,
            phase=phase,
            registry_path=registry,
        )


def test_discovery_and_preflight_accept_a_phase(registry):
    """The CLI applies the same phase scope as worker placement."""
    capacity_registry(registry)
    nodes = inventory(load_manifest(registry))
    nodes["items"].append(
        {
            "metadata": {"name": "small.example", "labels": {"driver-major": "570"}},
            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
        }
    )
    for phase, expected in [
        ("train", ["good.example"]),
        ("evaluation", ["good.example", "small.example"]),
    ]:
        result = cli(
            registry, "discover", "--process", "cuda-worker", "--phase", phase, payload=nodes
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["eligible_nodes"] == expected
    result = cli(
        registry,
        "preflight",
        "--process",
        "cuda-worker",
        "--phase",
        "evaluation",
        "--node",
        "small.example",
        payload=nodes,
    )
    assert result.returncode == 0, result.stderr
    result = cli(registry, "discover", "--phase", "train", payload=nodes)
    assert result.returncode != 0
    assert "phase" in result.stderr


def test_review_reports_capacity_phases_and_needs(registry):
    """Review output keeps the measured scope of an overdue capacity record."""
    from datetime import date
    from k8s.nodes.cluster_node_exclusions import review

    capacity_registry(registry)
    report = review(load_manifest(registry), date(2026, 11, 21))
    capacity = next(rule for rule in report["process_due"] if rule.get("kind") == "capacity")
    assert capacity["phases"] == ["train"]
    assert capacity["needs"] == {"gpu_memory_gib": 24, "runtime_minutes": 45}


def _gpu_job() -> dict:
    """Return a minimal Job that reserves one GPU."""
    container = {"name": "worker", "resources": {"limits": {"nvidia.com/gpu": "1"}}}
    return {"kind": "Job", "spec": {"template": {"spec": {"containers": [container]}}}}


# Each GPU family, compute major and compute minor in the December 2 node inventory.
_FLEET_GPUS = [
    ("maxwell", "5", "2"),
    ("pascal", "6", "1"),
    ("volta", "7", "0"),
    ("turing", "7", "5"),
    ("ampere", "8", "0"),
    ("ampere", "8", "6"),
    ("ada-lovelace", "8", "9"),
    ("hopper", "9", "0"),
    ("blackwell", "12", "0"),
]


@pytest.mark.parametrize(
    ("phase", "lowest"), [("train", (7, 0)), ("evaluation", (7, 0)), ("colmap", (7, 5))]
)
def test_gpu_phases_require_architectures_in_their_builds(phase, lowest):
    """Each GPU phase admits only the compute capabilities that its build has code for.

    The gsplat wheel has sm_70 to sm_90 code. The COLMAP binary has sm_75 to sm_90
    code: SIFT failed every image on a GTX 1080 Ti (6.1) and on a Tesla V100 (7.0).
    """
    from k8s.nodes.cluster_node_exclusions import matches_capabilities

    job = constrain_job_nodes(
        _gpu_job(), profiles=["dagster-runs"], gpu_process="video-splat-gpu", phase=phase
    )
    expressions = pod_spec_of(job)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"]
    selectors = [item for item in expressions if item["key"] != "kubernetes.io/hostname"]
    for family, major, minor in _FLEET_GPUS:
        labels = {
            "nvidia.com/gpu.family": family,
            "nvidia.com/gpu.compute.major": major,
            "nvidia.com/gpu.compute.minor": minor,
        }
        accepted = lowest <= (int(major), int(minor)) and int(major) <= 9
        assert matches_capabilities(labels, selectors) is accepted, (phase, family)
    assert not matches_capabilities({}, selectors)


def _selectors(job: dict) -> list[dict]:
    """Return the non-hostname selectors of the first required node term."""
    expressions = pod_spec_of(job)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"]
    return [item for item in expressions if item["key"] != "kubernetes.io/hostname"]


@pytest.mark.parametrize(
    ("card_mib", "accepted"), [(11264, False), (11999, False), (12000, True), (16384, True)]
)
def test_gpu_memory_need_admits_cards_at_or_above_the_need(card_mib, accepted):
    """A scene memory need of 12,000 MiB admits a 12,000 MiB card and refuses 11 GB cards.

    Kubernetes `Gt` is strict, so the selector names one MiB less than the need.
    """
    from k8s.nodes.cluster_node_exclusions import matches_capabilities

    job = constrain_job_nodes(
        _gpu_job(),
        profiles=["dagster-runs"],
        gpu_process="video-splat-gpu",
        phase="train",
        gpu_memory_mib=12000,
    )
    selectors = _selectors(job)
    assert {"key": "nvidia.com/gpu.memory", "operator": "Gt", "values": ["11999"]} in selectors
    labels = {"nvidia.com/gpu.compute.major": "7", "nvidia.com/gpu.memory": str(card_mib)}
    assert matches_capabilities(labels, selectors) is accepted


@pytest.mark.parametrize("need", [None, 0])
def test_no_gpu_memory_need_adds_no_memory_selector(need):
    """A profile without a need, or with a need of 0, keeps the current placement."""
    job = constrain_job_nodes(
        _gpu_job(),
        profiles=["dagster-runs"],
        gpu_process="video-splat-gpu",
        phase="train",
        gpu_memory_mib=need,
    )
    assert all(item["key"] != "nvidia.com/gpu.memory" for item in _selectors(job))


def test_gpu_free_job_ignores_the_gpu_memory_need(registry):
    """A Job without a GPU reservation takes no memory selector, like its process rules."""
    result = constrain_job_nodes(
        job(),
        profiles=["dagster-runs"],
        gpu_process="cuda-worker",
        registry_path=registry,
        gpu_memory_mib=12000,
    )
    assert "nvidia.com/gpu.memory" not in json.dumps(result)


@pytest.mark.parametrize(
    ("need", "scope"),
    [
        (-1, {"gpu_process": "video-splat-gpu"}),
        (12000, {}),
        (True, {"gpu_process": "video-splat-gpu"}),
    ],
)
def test_invalid_gpu_memory_need_fails_closed(need, scope):
    """A negative or boolean need, or a need without a GPU process, is refused."""
    with pytest.raises(ValueError, match="GPU memory need"):
        constrain_job_nodes(
            _gpu_job(), profiles=["dagster-runs"], gpu_memory_mib=need, **scope
        )


def test_cli_passes_the_gpu_memory_need(registry):
    """The constrain command takes the need as --gpu-memory-mib for GPU Jobs."""
    payload = _gpu_job()
    result = cli(
        registry,
        "constrain",
        "--profiles",
        "dagster-runs",
        "--gpu-process",
        "cuda-worker",
        "--gpu-memory-mib",
        "12000",
        payload=payload,
    )
    assert result.returncode == 0, result.stderr
    memory = {"key": "nvidia.com/gpu.memory", "operator": "Gt", "values": ["11999"]}
    assert memory in _selectors(yaml.safe_load(result.stdout))
    refused = cli(
        registry,
        "constrain",
        "--profiles",
        "dagster-runs",
        "--gpu-memory-mib",
        "12000",
        payload=payload,
    )
    assert refused.returncode != 0
    assert "GPU memory need" in refused.stderr
