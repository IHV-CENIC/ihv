"""Regression tests for guarded ThingsBoard Kafka topic durability reconciliation."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from sensors.thingsboard import kafka_topic_durability as durability_runtime
from sensors.thingsboard import kafka_topic_durability_kubernetes as durability_kubernetes
from sensors.thingsboard.kafka_topic_durability import (
    _resume_report,
)
from sensors.thingsboard.kafka_topic_durability_kubernetes import (
    KAFKA_ADMIN_HEAP_OPTS,
    _MUTATION_SCRIPT,
)
from sensors.thingsboard.kafka_topic_durability_plan import build_plan
from sensors.thingsboard import kafka_topic_durability_plan as durability_plan
from sensors.thingsboard.kafka_topic_durability_state import (
    parse_broker_properties,
    parse_topic_config_overrides,
    parse_topic_descriptions,
)


TOPICS = "\n".join(
    [
        "Topic: tb_core.0\tTopicId: core-id\tPartitionCount: 1\t"
        "ReplicationFactor: 3\tConfigs: min.insync.replicas=1,"
        "segment.bytes=52428800",
        "\tTopic: tb_core.0\tPartition: 0\tLeader: 1\tReplicas: 1,2,0\t"
        "Isr: 0,1,2\tElr: \tLastKnownElr:",
        "Topic: __consumer_offsets\tTopicId: offsets-id\tPartitionCount: 2\t"
        "ReplicationFactor: 3\tConfigs: cleanup.policy=compact",
        "\tTopic: __consumer_offsets\tPartition: 0\tLeader: 0\tReplicas: 0,1,2\t"
        "Isr: 0,1,2\tElr: \tLastKnownElr:",
        "\tTopic: __consumer_offsets\tPartition: 1\tLeader: 1\tReplicas: 1,2,0\t"
        "Isr: 0,1,2\tElr: \tLastKnownElr:",
        "",
    ]
)

BROKER_PROPERTIES = """\
default.replication.factor=3
min.insync.replicas=2
offsets.topic.replication.factor=3
transaction.state.log.min.isr=2
transaction.state.log.replication.factor=3
"""

QUORUM = """\
ClusterId: cluster
LeaderId: 1
MaxFollowerLag: 0
MaxFollowerLagTimeMs: 0
CurrentVoters: [{"id": 0}, {"id": 1}, {"id": 2}]
"""

TOPIC_CONFIGS = "\n".join(
    [
        "Dynamic configs for topic tb_core.0 are:",
        "  min.insync.replicas=1 sensitive=false synonyms={"
        "DYNAMIC_TOPIC_CONFIG:min.insync.replicas=1, "
        "STATIC_BROKER_CONFIG:min.insync.replicas=2}",
        "Dynamic configs for topic __consumer_offsets are:",
        "  min.insync.replicas=2 sensitive=false synonyms={"
        "STATIC_BROKER_CONFIG:min.insync.replicas=2, "
        "DEFAULT_CONFIG:min.insync.replicas=1}",
        "",
    ]
)


def _statefulset() -> dict[str, object]:
    """Return a Kafka StatefulSet whose three brokers are all ready and updated."""

    return {
        "spec": {"replicas": 3},
        "status": {
            "readyReplicas": 3,
            "currentReplicas": 3,
            "updatedReplicas": 3,
            "currentRevision": "revision",
            "updateRevision": "revision",
        },
    }


def _plan(
    topic_output: str = TOPICS, topic_config_output: str = TOPIC_CONFIGS
) -> dict[str, object]:
    """Build a durability plan from the sample broker, quorum, and topic output."""

    return build_plan(
        context="nrp-ordingj",
        statefulset=_statefulset(),
        broker_properties=parse_broker_properties(BROKER_PROPERTIES),
        quorum_status=QUORUM,
        topics=parse_topic_descriptions(
            topic_output,
            min_isr_overrides=parse_topic_config_overrides(topic_config_output),
        ),
    )


def test_plan_changes_only_the_explicit_thingsboard_override() -> None:
    """Keep inherited broker defaults intact and retain exact rollback values."""
    plan = _plan()

    assert plan["topic_count"] == 2
    assert plan["partition_count"] == 3
    assert plan["topic_min_isr_override_counts"] == {"1": 1, "inherited": 1}
    assert plan["changes"] == [
        {"desired_override": 2, "previous_override": 1, "topic": "tb_core.0"}
    ]
    assert len(plan["plan_sha256"]) == 64


def test_plan_accepts_namespace_scoped_operator_context() -> None:
    """Accept the namespace-scoped operator context and plan both topics."""

    plan = build_plan(
        context="ihv-cenic",
        statefulset=_statefulset(),
        broker_properties=parse_broker_properties(BROKER_PROPERTIES),
        quorum_status=QUORUM,
        topics=parse_topic_descriptions(
            TOPICS,
            min_isr_overrides=parse_topic_config_overrides(TOPIC_CONFIGS),
        ),
    )

    assert plan["topic_count"] == 2


def test_plan_accepts_fully_updated_on_delete_statefulset() -> None:
    """Accept an OnDelete StatefulSet whose brokers all carry the current revision."""

    statefulset = deepcopy(_statefulset())
    statefulset["spec"]["updateStrategy"] = {"type": "OnDelete"}  # type: ignore[index]
    statefulset["status"]["currentReplicas"] = 0  # type: ignore[index]
    statefulset["status"]["currentRevision"] = "prior-revision"  # type: ignore[index]

    plan = build_plan(
        context="ihv-cenic",
        statefulset=statefulset,
        broker_properties=parse_broker_properties(BROKER_PROPERTIES),
        quorum_status=QUORUM,
        topics=parse_topic_descriptions(
            TOPICS,
            min_isr_overrides=parse_topic_config_overrides(TOPIC_CONFIGS),
        ),
    )

    assert plan["topic_count"] == 2


@pytest.mark.parametrize("context", ["nautilus", "unrelated-project"])
def test_plan_rejects_unrelated_kubectl_context(context: str) -> None:
    """Refuse to plan against a kubectl context outside this project."""

    with pytest.raises(ValueError, match="unexpected kubectl context"):
        build_plan(
            context=context,
            statefulset=_statefulset(),
            broker_properties=parse_broker_properties(BROKER_PROPERTIES),
            quorum_status=QUORUM,
            topics=parse_topic_descriptions(TOPICS),
        )


@pytest.mark.parametrize(
    ("context", "ready", "strategy", "isr", "drift", "error"),
    [
        ("nautilus", 3, "OnDelete", "0,1,2", False, None),
        ("unrelated-project", 3, "OnDelete", "0,1,2", False, "unexpected kubectl context"),
        ("nautilus", 2, "OnDelete", "0,1,2", False, "three desired, ready"),
        ("nautilus", 3, "RollingUpdate", "0,1,2", False, "three desired, ready, and updated"),
        ("nautilus", 3, "OnDelete", "0,1", False, "under-replicated"),
        ("nautilus", 3, "OnDelete", "0,1,2", True, "broker durability properties differ"),
    ],
)
def test_verify_durability_during_a_guarded_rollout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    context: str,
    ready: int,
    strategy: str,
    isr: str,
    drift: bool,
    error: str | None,
) -> None:
    """Check the read-only entry point against phased and unsafe Kafka states."""
    statefulset = {
        "spec": {"replicas": 3, "updateStrategy": {"type": strategy}},
        "status": {"readyReplicas": ready, "updatedReplicas": 2},
    }
    responses = iter(
        (
            context,
            json.dumps(statefulset),
            QUORUM,
            TOPICS.replace("Isr: 0,1,2", f"Isr: {isr}", 1),
            TOPIC_CONFIGS.replace("replicas=1", "replicas=2"),
        )
    )
    brokers = []

    def kubectl(args: list[str]) -> str:
        if "server.properties" not in args[-1]:
            return next(responses)
        pod = args[args.index("exec") + 1]
        brokers.append(pod)
        if drift and pod == "thingsboard-native-kafka-2":
            return BROKER_PROPERTIES.replace("min.insync.replicas=2", "min.insync.replicas=1")
        return BROKER_PROPERTIES

    monkeypatch.setattr(durability_kubernetes, "_run_kubectl", kubectl)

    if error is None:
        assert durability_runtime.main(["--verify"]) == 0
        assert json.loads(capsys.readouterr().out)["status"] == "verified"
        assert brokers == [f"thingsboard-native-kafka-{ordinal}" for ordinal in range(3)]
    else:
        with pytest.raises(ValueError, match=error):
            durability_runtime.main(["--verify"])


def test_verify_cannot_be_combined_with_mutations(capsys: pytest.CaptureFixture[str]) -> None:
    """Reject an explicit write request before the read-only verifier can run."""
    with pytest.raises(SystemExit, match="2"):
        durability_runtime.main(["--verify", "--apply"])

    assert "not allowed with argument" in capsys.readouterr().err


def test_apply_rejects_a_verification_plan_before_writing(tmp_path: Path) -> None:
    """Keep relaxed captures outside the approved mutation path."""
    plan = build_plan(
        context="nautilus",
        statefulset=_statefulset(),
        broker_properties=parse_broker_properties(BROKER_PROPERTIES),
        quorum_status=QUORUM,
        topics=parse_topic_descriptions(TOPICS),
        verify_only=True,
    )
    assert plan["changes"]
    report = tmp_path / "apply.json"

    with pytest.raises(ValueError, match="verification-only"):
        durability_runtime.apply_plan(
            plan, approved_plan_sha256=plan["plan_sha256"], report_path=report
        )

    assert not report.exists()


def test_config_parser_distinguishes_dynamic_overrides_from_broker_inheritance() -> None:
    """Report a dynamic per-topic override as a value and an inherited setting as None."""

    assert parse_topic_config_overrides(TOPIC_CONFIGS) == {
        "__consumer_offsets": None,
        "tb_core.0": 1,
    }


def test_mutation_admin_process_uses_a_bounded_heap() -> None:
    """Run the Kafka admin process under a bounded JVM heap."""

    assert f'KAFKA_HEAP_OPTS="{KAFKA_ADMIN_HEAP_OPTS}"' in _MUTATION_SCRIPT
    assert KAFKA_ADMIN_HEAP_OPTS == "-Xms64m -Xmx256m"


def test_direct_owners_are_not_exported_from_runtime() -> None:
    """Keep parsing, policy, and Kubernetes effects on their direct module surfaces."""

    for name in (
        "TopicState",
        "apply_operations",
        "build_plan",
        "capture_plan",
        "parse_broker_properties",
        "parse_quorum_status",
        "parse_topic_config_overrides",
        "parse_topic_descriptions",
    ):
        assert not hasattr(durability_runtime, name)
    for name in (
        "TopicState",
        "TOPIC_CONFIG_KEY",
        "parse_broker_properties",
        "parse_quorum_status",
        "parse_topic_config_overrides",
        "parse_topic_descriptions",
    ):
        assert not hasattr(durability_plan, name)


def test_plan_hash_covers_the_complete_topic_inventory() -> None:
    """Detect a new topic even when it already has a conforming override."""
    extra = (
        TOPICS + "Topic: tb_new\tTopicId: new-id\tPartitionCount: 1\t"
        "ReplicationFactor: 3\tConfigs: min.insync.replicas=2\n"
        "\tTopic: tb_new\tPartition: 0\tLeader: 2\tReplicas: 2,0,1\t"
        "Isr: 0,1,2\tElr: \tLastKnownElr:\n"
    )
    extra_configs = (
        TOPIC_CONFIGS + "Dynamic configs for topic tb_new are:\n"
        "  min.insync.replicas=2 sensitive=false synonyms={"
        "DYNAMIC_TOPIC_CONFIG:min.insync.replicas=2, "
        "STATIC_BROKER_CONFIG:min.insync.replicas=2}\n"
    )

    assert _plan()["plan_sha256"] != _plan(extra, extra_configs)["plan_sha256"]


def test_plan_hash_excludes_transient_but_guarded_quorum_telemetry() -> None:
    """Keep approval stable while every capture still guards live quorum state."""
    baseline = _plan()
    active_quorum = QUORUM.replace("LeaderId: 1", "LeaderId: 2").replace(
        "MaxFollowerLag: 0", "MaxFollowerLag: 1"
    )
    active = build_plan(
        context="nrp-ordingj",
        statefulset=_statefulset(),
        broker_properties=parse_broker_properties(BROKER_PROPERTIES),
        quorum_status=active_quorum,
        topics=parse_topic_descriptions(
            TOPICS,
            min_isr_overrides=parse_topic_config_overrides(TOPIC_CONFIGS),
        ),
    )

    assert active["quorum"] != baseline["quorum"]
    assert active["plan_sha256"] == baseline["plan_sha256"]


@pytest.mark.parametrize(
    ("topic_output", "message"),
    [
        (
            TOPICS.replace("ReplicationFactor: 3", "ReplicationFactor: 2", 1),
            "replication factor 3",
        ),
        (TOPICS.replace("Isr: 0,1,2", "Isr: 0,1", 1), "under-replicated"),
        (TOPICS.replace("Leader: 1", "Leader: -1", 1), "offline"),
    ],
)
def test_plan_fails_closed_on_unhealthy_topic_state(topic_output: str, message: str) -> None:
    """Refuse to plan while any topic reports an unhealthy replica state."""

    with pytest.raises(ValueError, match=message):
        _plan(topic_output)


@pytest.mark.parametrize("replica_field", ["readyReplicas", "updatedReplicas"])
def test_plan_fails_closed_on_statefulset_drift(replica_field: str) -> None:
    """Refuse to plan unless three brokers are desired, ready, and updated."""

    statefulset = deepcopy(_statefulset())
    statefulset["spec"]["updateStrategy"] = {"type": "OnDelete"}  # type: ignore[index]
    statefulset["status"][replica_field] = 2  # type: ignore[index]
    with pytest.raises(ValueError, match="three desired, ready, and updated"):
        build_plan(
            context="nrp-ordingj",
            statefulset=statefulset,
            broker_properties=parse_broker_properties(BROKER_PROPERTIES),
            quorum_status=QUORUM,
            topics=parse_topic_descriptions(TOPICS),
        )


def test_plan_allows_active_metadata_but_rejects_excessive_quorum_lag() -> None:
    """Allow an active metadata quorum, and refuse a follower lag over the limit."""

    assert _plan()["quorum"]["max_follower_lag"] == 0

    with pytest.raises(ValueError, match="follower lag exceeds"):
        build_plan(
            context="nrp-ordingj",
            statefulset=_statefulset(),
            broker_properties=parse_broker_properties(BROKER_PROPERTIES),
            quorum_status=QUORUM.replace("MaxFollowerLag: 0", "MaxFollowerLag: 11"),
            topics=parse_topic_descriptions(TOPICS),
        )


def test_interrupted_apply_resume_preserves_the_complete_rollback_scope(
    tmp_path: Path,
) -> None:
    """Keep every original change in the rollback scope when a partial apply resumes."""

    original = _plan()
    original.update(
        {
            "broker_pod": "thingsboard-native-kafka-0",
            "kubectl_context": "nrp-ordingj",
            "namespace": "nrp-thingsboard",
            "status": "applying",
        }
    )
    second_change = {
        "desired_override": 2,
        "previous_override": 1,
        "topic": "tb_second",
    }
    original["changes"].append(second_change)
    original["change_count"] = 2
    report_path = tmp_path / "apply.json"
    report_path.write_text(json.dumps(original), encoding="utf-8")
    resumed = deepcopy(original)
    resumed["changes"] = [second_change]
    resumed["change_count"] = 1
    inventory = resumed["inventory"]
    inventory.append(
        {
            "min_isr_override": 1,
            "name": "tb_second",
            "offline_partition_count": 0,
            "partition_count": 1,
            "partition_isr_counts": [3],
            "partition_replica_counts": [3],
            "replication_factor": 3,
        }
    )
    next(item for item in inventory if item["name"] == "tb_core.0")["min_isr_override"] = 2

    report = _resume_report(report_path, plan=resumed)

    assert report is not None
    assert report["change_count"] == 2
    assert report["changes"] == original["changes"]

    drifted_properties = BROKER_PROPERTIES.replace(
        "min.insync.replicas=2", "min.insync.replicas=1"
    )
    with pytest.raises(ValueError, match="broker durability properties"):
        build_plan(
            context="nrp-ordingj",
            statefulset=_statefulset(),
            broker_properties=parse_broker_properties(drifted_properties),
            quorum_status=QUORUM,
            topics=parse_topic_descriptions(TOPICS),
        )
