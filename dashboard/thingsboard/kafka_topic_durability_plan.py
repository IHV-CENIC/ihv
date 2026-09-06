"""Build deterministic Kafka topic durability plans from captured cluster state.

The live reconciliation command supplies Kubernetes and Kafka command output to this module.
This module owns parsing, fail-closed three-broker validation, and the stable inventory hash
used for operator approval; it performs no cluster or filesystem I/O.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any


ALLOWED_CONTEXTS = frozenset({"ihv-cenic", "nrp-ordingj"})
DEFAULT_DESIRED_MIN_ISR = 2
TOPIC_CONFIG_KEY = "min.insync.replicas"
MAX_KRAFT_FOLLOWER_LAG = 10
MAX_KRAFT_FOLLOWER_LAG_TIME_MS = 5_000

_TOPIC_HEADER = re.compile(
    r"^Topic:\s+(?P<name>\S+)\s+TopicId:\s+\S+\s+"
    r"PartitionCount:\s+(?P<partitions>\d+)\s+"
    r"ReplicationFactor:\s+(?P<replication_factor>\d+)\s+Configs:\s*(?P<configs>.*)$"
)
_PARTITION = re.compile(
    r"^\s*Topic:\s+(?P<name>\S+)\s+Partition:\s+(?P<partition>\d+)\s+"
    r"Leader:\s+(?P<leader>-?\d+)\s+Replicas:\s*(?P<replicas>[0-9,]*)\s+"
    r"Isr:\s*(?P<isr>[0-9,]*)"
)


@dataclass(frozen=True)
class TopicState:
    """Represent one topic's durability-relevant configuration and partition state.

    Attributes:
        name: Kafka topic name.
        partition_count: Declared topic partition count.
        replication_factor: Declared topic replication factor.
        min_isr_override: Dynamic topic override, or ``None`` when the broker default applies.
        partition_replica_counts: Replica count for each partition in Kafka output order.
        partition_isr_counts: In-sync replica count for each partition in Kafka output order.
        offline_partition_count: Number of partitions without an elected leader.
    """

    name: str
    partition_count: int
    replication_factor: int
    min_isr_override: int | None
    partition_replica_counts: tuple[int, ...]
    partition_isr_counts: tuple[int, ...]
    offline_partition_count: int

    def report(self) -> dict[str, Any]:
        """Return the stable JSON-compatible representation used by plan hashing."""

        return {
            "min_isr_override": self.min_isr_override,
            "name": self.name,
            "offline_partition_count": self.offline_partition_count,
            "partition_count": self.partition_count,
            "partition_isr_counts": list(self.partition_isr_counts),
            "partition_replica_counts": list(self.partition_replica_counts),
            "replication_factor": self.replication_factor,
        }


def _comma_values(value: str) -> tuple[str, ...]:
    """Return nonempty values from a comma-delimited Kafka field."""

    return tuple(item for item in value.split(",") if item)


def parse_topic_config_overrides(output: str) -> dict[str, int | None]:
    """Parse dynamic topic-level minimum in-sync replica overrides.

    Args:
        output: Output from ``kafka-configs.sh --entity-type topics --describe``.

    Returns:
        Topic names mapped to their dynamic override, or ``None`` when the topic inherits its
        minimum ISR from the broker.

    Raises:
        ValueError: If topic headers are duplicated or absent.
    """

    overrides: dict[str, int | None] = {}
    topic: str | None = None
    for line in output.splitlines():
        header = re.match(r"^Dynamic configs for topic (\S+) are:$", line)
        if header:
            topic = header.group(1)
            if topic in overrides:
                raise ValueError(f"duplicate Kafka topic config header: {topic}")
            overrides[topic] = None
            continue
        if topic is None or not line.startswith(f"  {TOPIC_CONFIG_KEY}="):
            continue
        dynamic = re.search(rf"DYNAMIC_TOPIC_CONFIG:{re.escape(TOPIC_CONFIG_KEY)}=(\d+)", line)
        if dynamic:
            overrides[topic] = int(dynamic.group(1))
    if not overrides:
        raise ValueError("Kafka topic config description returned no topic headers")
    return overrides


def parse_topic_descriptions(
    output: str,
    *,
    min_isr_overrides: Mapping[str, int | None] | None = None,
) -> list[TopicState]:
    """Parse Kafka 4 topic descriptions into stable durability records.

    Args:
        output: Output from ``kafka-topics.sh --describe``.
        min_isr_overrides: Optional authoritative dynamic overrides captured separately from
            ``kafka-configs.sh``.

    Returns:
        Topic records ordered by topic name.

    Raises:
        ValueError: If headers are missing or duplicated, topic/config inventories disagree,
            or the emitted partition rows do not match each declared partition count.
    """

    headers, partitions = _scanned_descriptions(output)
    _require_matching_inventories(headers, partitions, min_isr_overrides)
    return [
        _topic_state(
            name,
            headers[name],
            partitions.get(name, []),
            min_isr_overrides=min_isr_overrides,
        )
        for name in sorted(headers)
    ]


def _scanned_descriptions(
    output: str,
) -> tuple[dict[str, tuple[int, int, int | None]], dict[str, list[tuple[int, int, int]]]]:
    """Scan the describe output into its topic headers and its partition rows.

    The two row kinds are interleaved and matched by topic name, so both are collected
    in one pass rather than by scanning the output twice.

    Args:
        output: Output from ``kafka-topics.sh --describe``.

    Returns:
        Each topic's partition count, replication factor, and described minimum ISR,
        plus the replica count, ISR count, and offline flag of each partition row.

    Raises:
        ValueError: If one topic carries two headers.
    """

    headers: dict[str, tuple[int, int, int | None]] = {}
    partitions: dict[str, list[tuple[int, int, int]]] = {}
    for line in output.splitlines():
        header = _TOPIC_HEADER.match(line)
        if header:
            name = header.group("name")
            if name in headers:
                raise ValueError(f"duplicate Kafka topic header: {name}")
            min_isr_match = re.search(
                rf"(?:^|,){re.escape(TOPIC_CONFIG_KEY)}=(\d+)(?:,|$)",
                header.group("configs"),
            )
            headers[name] = (
                int(header.group("partitions")),
                int(header.group("replication_factor")),
                int(min_isr_match.group(1)) if min_isr_match else None,
            )
            continue
        partition = _PARTITION.match(line)
        if partition:
            name = partition.group("name")
            replicas = _comma_values(partition.group("replicas"))
            isr = _comma_values(partition.group("isr"))
            offline = int(partition.group("leader")) < 0
            partitions.setdefault(name, []).append((len(replicas), len(isr), int(offline)))
    return headers, partitions


def _require_matching_inventories(
    headers: Mapping[str, tuple[int, int, int | None]],
    partitions: Mapping[str, list[tuple[int, int, int]]],
    min_isr_overrides: Mapping[str, int | None] | None,
) -> None:
    """Refuse a description whose parts disagree about which topics exist.

    A partition row with no header, or a config inventory covering a different topic
    set, means the two commands ran against different state. Planning from that would
    read one topic's durability from another topic's numbers.

    Args:
        headers: Scanned topic headers.
        partitions: Scanned partition rows.
        min_isr_overrides: Optional dynamic overrides captured separately.

    Raises:
        ValueError: If no header was found, a partition row has no header, or the
            config inventory covers a different topic set.
    """

    if not headers:
        raise ValueError("Kafka topic description returned no topic headers")
    unknown_partition_topics = set(partitions) - set(headers)
    if unknown_partition_topics:
        raise ValueError(
            "Kafka partition rows lacked topic headers: "
            + ", ".join(sorted(unknown_partition_topics))
        )
    if min_isr_overrides is not None and set(min_isr_overrides) != set(headers):
        raise ValueError("Kafka topic and config descriptions cover different topic sets")


def _topic_state(
    name: str,
    header: tuple[int, int, int | None],
    partition_rows: list[tuple[int, int, int]],
    *,
    min_isr_overrides: Mapping[str, int | None] | None,
) -> TopicState:
    """Project one topic's header and partition rows into its durability record.

    A separately captured config inventory is authoritative over the minimum ISR the
    describe output reported, because a dynamic override does not always appear there.

    Args:
        name: Topic name.
        header: That topic's partition count, replication factor, and described ISR.
        partition_rows: That topic's partition rows.
        min_isr_overrides: Optional dynamic overrides captured separately.

    Returns:
        The topic's durability record.

    Raises:
        ValueError: If the described partition rows do not match the declared count.
    """

    partition_count, replication_factor, described_min_isr = header
    if len(partition_rows) != partition_count:
        raise ValueError(
            f"Kafka topic {name} declared {partition_count} partitions but described "
            f"{len(partition_rows)}"
        )
    return TopicState(
        name=name,
        partition_count=partition_count,
        replication_factor=replication_factor,
        min_isr_override=(
            described_min_isr if min_isr_overrides is None else min_isr_overrides[name]
        ),
        partition_replica_counts=tuple(
            replica_count for replica_count, _isr_count, _offline in partition_rows
        ),
        partition_isr_counts=tuple(
            isr_count for _replica_count, isr_count, _offline in partition_rows
        ),
        offline_partition_count=sum(
            offline for _replica_count, _isr_count, offline in partition_rows
        ),
    )


def parse_broker_properties(output: str) -> dict[str, int]:
    """Parse the static broker properties required by the durability contract.

    Args:
        output: Newline-delimited ``key=value`` broker properties.

    Returns:
        Parsed integer property values.

    Raises:
        ValueError: If a value is not an integer or a required property is absent.
    """

    properties: dict[str, int] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        properties[key] = int(value)
    required = {
        "default.replication.factor",
        "min.insync.replicas",
        "offsets.topic.replication.factor",
        "transaction.state.log.min.isr",
        "transaction.state.log.replication.factor",
    }
    missing = required - properties.keys()
    if missing:
        raise ValueError("Kafka broker properties are missing: " + ", ".join(sorted(missing)))
    return properties


def parse_quorum_status(output: str) -> dict[str, Any]:
    """Parse the KRaft leader, voter, and follower-lag state.

    Args:
        output: Output from ``kafka-metadata-quorum.sh describe --status``.

    Returns:
        A JSON-compatible quorum summary with sorted voter IDs.

    Raises:
        ValueError: If numeric or JSON-valued quorum fields are malformed.
    """

    fields = {
        key.strip(): value.strip()
        for line in output.splitlines()
        if ":" in line
        for key, value in [line.split(":", 1)]
    }
    return {
        "cluster_id": fields.get("ClusterId", ""),
        "current_voter_ids": sorted(
            int(voter["id"]) for voter in json.loads(fields.get("CurrentVoters", "[]"))
        ),
        "leader_id": int(fields.get("LeaderId", "-1")),
        "max_follower_lag": int(fields.get("MaxFollowerLag", "-1")),
        "max_follower_lag_time_ms": int(fields.get("MaxFollowerLagTimeMs", "-1")),
    }


def _assert_cluster_contract(
    *,
    context: str,
    statefulset: Mapping[str, Any],
    broker_properties: Mapping[str, int],
    quorum_status: str,
    topics: Sequence[TopicState],
    desired_min_isr: int,
) -> None:
    """Reject cluster state that cannot safely support the requested topic policy."""

    if context not in ALLOWED_CONTEXTS:
        raise ValueError(f"refusing Kafka mutation from unexpected kubectl context: {context}")
    replicas = int(statefulset["spec"]["replicas"])
    update_strategy = (
        statefulset["spec"].get("updateStrategy", {}).get("type", "RollingUpdate")
    )
    status = statefulset.get("status", {})
    ready = int(status.get("readyReplicas", 0))
    current = int(status.get("currentReplicas", 0))
    updated = int(status.get("updatedReplicas", 0))
    expected_counts = (3, 3, 3)
    if (replicas, ready, updated) != expected_counts:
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

    quorum = parse_quorum_status(quorum_status)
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


def build_plan(
    *,
    context: str,
    statefulset: Mapping[str, Any],
    broker_properties: Mapping[str, int],
    quorum_status: str,
    topics: Sequence[TopicState],
    desired_min_isr: int = DEFAULT_DESIRED_MIN_ISR,
) -> dict[str, Any]:
    """Validate captured health and build a deterministic topic-change plan.

    Args:
        context: Active kubectl context name.
        statefulset: Parsed Kafka StatefulSet resource.
        broker_properties: Parsed static Kafka durability settings.
        quorum_status: Raw KRaft quorum status output.
        topics: Parsed topic inventory.
        desired_min_isr: Required broker and dynamic topic minimum ISR.

    Returns:
        A JSON-compatible plan whose SHA-256 covers the complete stable topic inventory and
        broker policy, excluding transient but independently guarded quorum telemetry.

    Raises:
        ValueError: If the context, StatefulSet, broker, quorum, or topic state violates the
            three-broker durability contract.
    """

    _assert_cluster_contract(
        context=context,
        statefulset=statefulset,
        broker_properties=broker_properties,
        quorum_status=quorum_status,
        topics=topics,
        desired_min_isr=desired_min_isr,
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
    plan_contract = {
        "broker_properties": dict(sorted(broker_properties.items())),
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
    return {
        "broker_properties": dict(sorted(broker_properties.items())),
        "change_count": len(changes),
        "changes": changes,
        "desired_min_isr": desired_min_isr,
        "inventory": inventory,
        "partition_count": sum(topic.partition_count for topic in topics),
        "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "quorum": parse_quorum_status(quorum_status),
        "topic_count": len(topics),
        "topic_min_isr_override_counts": dict(sorted(override_counts.items())),
    }
