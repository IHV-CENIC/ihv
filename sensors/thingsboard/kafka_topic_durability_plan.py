"""Build deterministic Kafka topic durability plans from captured cluster state.

The live reconciliation command supplies Kubernetes and Kafka command output to this module.
This module owns fail-closed three-broker validation and the stable inventory hash used for
operator approval. Parsing belongs to
:mod:`sensors.thingsboard.kafka_topic_durability_state`.
Neither module performs cluster or filesystem I/O.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import hashlib
import json
from typing import Any

from sensors.thingsboard import kafka_topic_durability_state as durability_state


ALLOWED_CONTEXTS = frozenset({"ihv-cenic", "nrp-ordingj"})
_VERIFICATION_CONTEXTS = ALLOWED_CONTEXTS | {"nautilus"}
DEFAULT_DESIRED_MIN_ISR = 2
MAX_KRAFT_FOLLOWER_LAG = 10
MAX_KRAFT_FOLLOWER_LAG_TIME_MS = 5_000


def _validate_cluster_contract(
    *,
    context: str,
    statefulset: Mapping[str, Any],
    broker_properties: Mapping[str, int],
    quorum_status: str,
    topics: Sequence[durability_state.TopicState],
    desired_min_isr: int,
    verify_only: bool,
) -> dict[str, Any]:
    """Validate cluster policy and return the parsed quorum evidence.

    The plan report reuses the quorum that passed validation in this call.

    Raises:
        ValueError: If captured state cannot support the requested topic policy.
    """

    allowed_contexts = _VERIFICATION_CONTEXTS if verify_only else ALLOWED_CONTEXTS
    if context not in allowed_contexts:
        operation = "verification" if verify_only else "mutation"
        raise ValueError(
            f"refusing Kafka {operation} from unexpected kubectl context: {context}"
        )
    replicas = int(statefulset["spec"]["replicas"])
    update_strategy = (
        statefulset["spec"].get("updateStrategy", {}).get("type", "RollingUpdate")
    )
    status = statefulset.get("status", {})
    ready = int(status.get("readyReplicas", 0))
    current = int(status.get("currentReplicas", 0))
    updated = int(status.get("updatedReplicas", 0))
    phased_verification = verify_only and update_strategy == "OnDelete" and 0 <= updated <= 3
    if replicas != 3 or ready != 3 or (updated != 3 and not phased_verification):
        raise ValueError(
            "Kafka StatefulSet must have three desired, ready, and updated replicas; "
            f"observed desired={replicas} ready={ready} current={current} updated={updated}"
        )
    if update_strategy != "OnDelete" and (
        current != replicas or status.get("currentRevision") != status.get("updateRevision")
    ):
        raise ValueError("Kafka StatefulSet revisions do not match")

    expected_broker_properties = {
        "default.replication.factor": 3,
        "min.insync.replicas": desired_min_isr,
        "offsets.topic.replication.factor": 3,
        "transaction.state.log.min.isr": desired_min_isr,
        "transaction.state.log.replication.factor": 3,
    }
    if dict(broker_properties) != expected_broker_properties:
        raise ValueError(
            "Kafka broker durability properties do not match the three-broker contract: "
            f"{dict(broker_properties)}"
        )

    quorum = durability_state.parse_quorum_status(quorum_status)
    if quorum["leader_id"] < 0:
        raise ValueError("Kafka KRaft quorum has no leader")
    if (
        quorum["max_follower_lag"] < 0
        or quorum["max_follower_lag_time_ms"] < 0
        or quorum["max_follower_lag"] > MAX_KRAFT_FOLLOWER_LAG
        or quorum["max_follower_lag_time_ms"] > MAX_KRAFT_FOLLOWER_LAG_TIME_MS
    ):
        raise ValueError("Kafka KRaft quorum follower lag exceeds the bounded contract")
    if quorum["current_voter_ids"] != [0, 1, 2]:
        raise ValueError("Kafka KRaft quorum does not contain voters 0, 1, and 2")

    invalid_replication = [topic.name for topic in topics if topic.replication_factor != 3]
    if invalid_replication:
        raise ValueError(
            "Kafka topics do not all have replication factor 3: "
            + ", ".join(invalid_replication[:10])
        )
    unhealthy = [
        topic.name
        for topic in topics
        if topic.offline_partition_count
        or any(count != topic.replication_factor for count in topic.partition_replica_counts)
        or any(count != topic.replication_factor for count in topic.partition_isr_counts)
    ]
    if unhealthy:
        raise ValueError(
            "Kafka topics have offline or under-replicated partitions: "
            + ", ".join(unhealthy[:10])
        )

    return quorum


def build_plan(
    *,
    context: str,
    statefulset: Mapping[str, Any],
    broker_properties: Mapping[str, int],
    quorum_status: str,
    topics: Sequence[durability_state.TopicState],
    desired_min_isr: int = DEFAULT_DESIRED_MIN_ISR,
    verify_only: bool = False,
) -> dict[str, Any]:
    """Validate captured health and build a deterministic topic-change plan.

    Args:
        context: Active kubectl context name.
        statefulset: Parsed Kafka StatefulSet resource.
        broker_properties: Parsed static Kafka durability settings.
        quorum_status: Raw KRaft quorum status output.
        topics: Parsed topic inventory.
        desired_min_isr: Required broker and dynamic topic minimum ISR.
        verify_only: Allow a healthy OnDelete rollout for read-only verification.

    Returns:
        A JSON-compatible plan whose SHA-256 covers the complete stable topic inventory and
        broker policy, excluding transient but independently guarded quorum telemetry.

    Raises:
        ValueError: If the context, StatefulSet, broker, quorum, or topic state violates the
            three-broker durability contract.
    """

    quorum = _validate_cluster_contract(
        context=context,
        statefulset=statefulset,
        broker_properties=broker_properties,
        quorum_status=quorum_status,
        topics=topics,
        desired_min_isr=desired_min_isr,
        verify_only=verify_only,
    )
    inventory = [topic.report() for topic in topics]
    changes = [
        {
            "desired_override": desired_min_isr,
            "previous_override": topic.min_isr_override,
            "topic": topic.name,
        }
        for topic in topics
        if topic.min_isr_override not in {None, desired_min_isr}
    ]
    broker_policy = dict(sorted(broker_properties.items()))
    plan_contract = {
        "broker_properties": broker_policy,
        "desired_min_isr": desired_min_isr,
        "inventory": inventory,
    }
    plan_bytes = json.dumps(
        plan_contract,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    override_counts = Counter(
        "inherited" if topic.min_isr_override is None else str(topic.min_isr_override)
        for topic in topics
    )
    report = {
        "broker_properties": broker_policy,
        "change_count": len(changes),
        "changes": changes,
        "desired_min_isr": desired_min_isr,
        "inventory": inventory,
        "partition_count": sum(topic.partition_count for topic in topics),
        "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "quorum": quorum,
        "topic_count": len(topics),
        "topic_min_isr_override_counts": dict(sorted(override_counts.items())),
    }
    if verify_only:
        report["verification_only"] = True
    return report
