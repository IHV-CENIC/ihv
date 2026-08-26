#!/usr/bin/env python3
"""Plan, apply, verify, and roll back ThingsBoard Kafka topic durability."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from dashboard import kubectl_transport
from scripts.json_helpers import load_json_object, write_json_object_atomically
from scripts.time_helpers import utc_now_iso


DEFAULT_CONTEXT = "nrp-ordingj"
DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_BROKER_POD = "thingsboard-native-kafka-0"
DEFAULT_DESIRED_MIN_ISR = 2
KAFKA_BIN = "/opt/bitnami/kafka/bin"
TOPIC_CONFIG_KEY = "min.insync.replicas"
KAFKA_ADMIN_HEAP_OPTS = "-Xms64m -Xmx256m"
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
_TOPIC_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


@dataclass(frozen=True)
class TopicState:
    """One topic's durability-relevant configuration and partition state."""

    name: str
    partition_count: int
    replication_factor: int
    min_isr_override: int | None
    partition_replica_counts: tuple[int, ...]
    partition_isr_counts: tuple[int, ...]
    offline_partition_count: int

    def report(self) -> dict[str, Any]:
        """Return the stable report representation used by plan hashing."""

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
    return tuple(item for item in value.split(",") if item)


def parse_topic_config_overrides(output: str) -> dict[str, int | None]:
    """Return only dynamic topic-level min ISR overrides from Kafka config metadata."""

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
    """Parse Kafka 4 topic descriptions into stable topic durability records."""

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

    topics: list[TopicState] = []
    for name in sorted(headers):
        partition_count, replication_factor, described_min_isr = headers[name]
        min_isr_override = (
            described_min_isr if min_isr_overrides is None else min_isr_overrides[name]
        )
        partition_rows = partitions.get(name, [])
        if len(partition_rows) != partition_count:
            raise ValueError(
                f"Kafka topic {name} declared {partition_count} partitions but described "
                f"{len(partition_rows)}"
            )
        topics.append(
            TopicState(
                name=name,
                partition_count=partition_count,
                replication_factor=replication_factor,
                min_isr_override=min_isr_override,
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
        )
    return topics


def parse_broker_properties(output: str) -> dict[str, int]:
    """Parse the checked static broker durability properties."""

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
    """Parse the KRaft leader, voter, and bounded follower-lag state."""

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
    if context != DEFAULT_CONTEXT:
        raise ValueError(f"refusing Kafka mutation from unexpected kubectl context: {context}")
    replicas = int(statefulset["spec"]["replicas"])
    status = statefulset.get("status", {})
    ready = int(status.get("readyReplicas", 0))
    current = int(status.get("currentReplicas", 0))
    updated = int(status.get("updatedReplicas", 0))
    if (replicas, ready, current, updated) != (3, 3, 3, 3):
        raise ValueError(
            "Kafka StatefulSet must have three desired, ready, current, and updated replicas; "
            f"observed desired={replicas} ready={ready} current={current} updated={updated}"
        )
    if status.get("currentRevision") != status.get("updateRevision"):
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
    """Validate current health and build one deterministic topic-change plan."""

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


def _run_kubectl(args: Sequence[str], *, input_text: str | None = None) -> str:
    return kubectl_transport.run(list(args), input_text=input_text)


def capture_plan(
    *,
    namespace: str = DEFAULT_NAMESPACE,
    broker_pod: str = DEFAULT_BROKER_POD,
    desired_min_isr: int = DEFAULT_DESIRED_MIN_ISR,
) -> dict[str, Any]:
    """Capture live cluster state and return a validated deterministic plan."""

    context = _run_kubectl(["config", "current-context"]).strip()
    statefulset = json.loads(
        _run_kubectl(
            [
                "-n",
                namespace,
                "get",
                "statefulset/thingsboard-native-kafka",
                "-o",
                "json",
            ]
        )
    )
    broker_properties = parse_broker_properties(
        _run_kubectl(
            [
                "-n",
                namespace,
                "exec",
                broker_pod,
                "--",
                "sh",
                "-eu",
                "-c",
                "grep -E '^(default.replication.factor|min.insync.replicas|"
                "offsets.topic.replication.factor|transaction.state.log.replication.factor|"
                "transaction.state.log.min.isr)=' /opt/bitnami/kafka/config/server.properties",
            ]
        )
    )
    quorum_status = _run_kubectl(
        [
            "-n",
            namespace,
            "exec",
            broker_pod,
            "--",
            "env",
            f"KAFKA_HEAP_OPTS={KAFKA_ADMIN_HEAP_OPTS}",
            f"{KAFKA_BIN}/kafka-metadata-quorum.sh",
            "--bootstrap-server",
            "127.0.0.1:9092",
            "describe",
            "--status",
        ]
    )
    topic_output = _run_kubectl(
        [
            "-n",
            namespace,
            "exec",
            broker_pod,
            "--",
            "env",
            f"KAFKA_HEAP_OPTS={KAFKA_ADMIN_HEAP_OPTS}",
            f"{KAFKA_BIN}/kafka-topics.sh",
            "--bootstrap-server",
            "127.0.0.1:9092",
            "--describe",
        ]
    )
    topic_config_output = _run_kubectl(
        [
            "-n",
            namespace,
            "exec",
            broker_pod,
            "--",
            "env",
            f"KAFKA_HEAP_OPTS={KAFKA_ADMIN_HEAP_OPTS}",
            f"{KAFKA_BIN}/kafka-configs.sh",
            "--bootstrap-server",
            "127.0.0.1:9092",
            "--entity-type",
            "topics",
            "--describe",
        ]
    )
    topics = parse_topic_descriptions(
        topic_output,
        min_isr_overrides=parse_topic_config_overrides(topic_config_output),
    )
    plan = build_plan(
        context=context,
        statefulset=statefulset,
        broker_properties=broker_properties,
        quorum_status=quorum_status,
        topics=topics,
        desired_min_isr=desired_min_isr,
    )
    plan.update(
        {
            "broker_pod": broker_pod,
            "kubectl_context": context,
            "namespace": namespace,
        }
    )
    return plan


_MUTATION_SCRIPT = f"""
set -eu
export KAFKA_HEAP_OPTS="{KAFKA_ADMIN_HEAP_OPTS}"
config_command={KAFKA_BIN}/kafka-configs.sh
while IFS='\t' read -r operation topic value; do
  [ -n "$topic" ] || continue
  case "$topic" in
    *[!A-Za-z0-9._-]*) echo "invalid Kafka topic name: $topic" >&2; exit 2 ;;
  esac
  case "$operation" in
    add)
      "$config_command" --bootstrap-server 127.0.0.1:9092 \
        --entity-type topics --entity-name "$topic" --alter \
        --add-config "{TOPIC_CONFIG_KEY}=$value" >/dev/null
      ;;
    delete)
      "$config_command" --bootstrap-server 127.0.0.1:9092 \
        --entity-type topics --entity-name "$topic" --alter \
        --delete-config "{TOPIC_CONFIG_KEY}" >/dev/null
      ;;
    *) echo "unsupported Kafka config operation: $operation" >&2; exit 2 ;;
  esac
done
""".strip()


def _apply_operations(
    operations: Sequence[tuple[str, str, int | None]],
    *,
    namespace: str,
    broker_pod: str,
) -> None:
    lines: list[str] = []
    for operation, topic, value in operations:
        if not _TOPIC_NAME.fullmatch(topic):
            raise ValueError(f"invalid Kafka topic name in mutation plan: {topic}")
        if operation == "add" and value is None:
            raise ValueError(f"Kafka add operation for {topic} has no value")
        lines.append(f"{operation}\t{topic}\t{'' if value is None else value}")
    _run_kubectl(
        [
            "-n",
            namespace,
            "exec",
            "-i",
            broker_pod,
            "--",
            "sh",
            "-eu",
            "-c",
            _MUTATION_SCRIPT,
        ],
        input_text="\n".join(lines) + "\n",
    )


def _base_report(plan: Mapping[str, Any], *, status: str) -> dict[str, Any]:
    report = dict(plan)
    report.update(
        {
            "credentials_in_report": False,
            "recorded_at": utc_now_iso(),
            "schema_version": 1,
            "status": status,
        }
    )
    return report


def _resume_report(
    report_path: Path,
    *,
    plan: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Validate and return an interrupted apply report without losing rollback scope."""

    if not report_path.exists():
        return None
    report = load_json_object(report_path)
    if report.get("status") != "applying":
        return None
    for key in ("namespace", "broker_pod", "desired_min_isr"):
        if report.get(key) != plan.get(key):
            raise ValueError(f"interrupted Kafka apply report drifted at {key}")
    original_changes = {str(change["topic"]): change for change in report.get("changes", [])}
    if not original_changes:
        raise ValueError("interrupted Kafka apply report has no rollback changes")
    current_changes = {str(change["topic"]): change for change in plan["changes"]}
    unexpected = current_changes.keys() - original_changes.keys()
    if unexpected:
        raise ValueError(
            "current Kafka apply plan contains topics outside the rollback report: "
            + ", ".join(sorted(unexpected)[:10])
        )
    current_inventory = {str(item["name"]): item for item in plan["inventory"]}
    for topic, change in original_changes.items():
        if topic not in current_inventory:
            raise ValueError(f"interrupted Kafka apply topic no longer exists: {topic}")
        observed = current_inventory[topic]["min_isr_override"]
        if observed not in {change["previous_override"], change["desired_override"]}:
            raise ValueError(f"interrupted Kafka apply topic drifted: {topic}")
        if observed == change["previous_override"] and topic not in current_changes:
            raise ValueError(f"interrupted Kafka apply omitted pending topic: {topic}")
    return report


def apply_plan(
    plan: Mapping[str, Any],
    *,
    approved_plan_sha256: str,
    report_path: Path,
) -> dict[str, Any]:
    """Persist rollback state, apply the exact approved plan, and verify readback."""

    if approved_plan_sha256 != plan["plan_sha256"]:
        raise ValueError(
            "approved Kafka durability plan hash does not match the current live plan: "
            f"expected {plan['plan_sha256']}"
        )
    report = _resume_report(report_path, plan=plan)
    if report is None:
        report = _base_report(plan, status="applying")
        report["rollback_command"] = [
            ".venv/bin/python",
            "-m",
            "dashboard.thingsboard.kafka_topic_durability",
            "--rollback-report",
            str(report_path),
            "--approved-plan-sha256",
            str(plan["plan_sha256"]),
            "--report",
            str(report_path.with_name(f"{report_path.stem}-rollback.json")),
        ]
    report.setdefault("apply_attempts", []).append(
        {
            "change_count": plan["change_count"],
            "plan_sha256": plan["plan_sha256"],
            "started_at": utc_now_iso(),
        }
    )
    report["status"] = "applying"
    write_json_object_atomically(report_path, report)
    operations = [
        ("add", str(change["topic"]), int(change["desired_override"]))
        for change in plan["changes"]
    ]
    if operations:
        _apply_operations(
            operations,
            namespace=str(plan["namespace"]),
            broker_pod=str(plan["broker_pod"]),
        )
    after = capture_plan(
        namespace=str(plan["namespace"]),
        broker_pod=str(plan["broker_pod"]),
        desired_min_isr=int(plan["desired_min_isr"]),
    )
    if after["change_count"]:
        raise RuntimeError(
            "Kafka topic durability apply did not settle: "
            f"{after['change_count']} topics still require changes"
        )
    report.update(
        {
            "after": after,
            "applied_change_count": report["change_count"],
            "recorded_at": utc_now_iso(),
            "status": "applied" if report["change_count"] else "already-compliant",
        }
    )
    write_json_object_atomically(report_path, report)
    return report


def rollback_plan(
    source_report: Mapping[str, Any],
    *,
    approved_plan_sha256: str,
    report_path: Path,
) -> dict[str, Any]:
    """Restore every exact pre-apply override retained by one approved report."""

    if source_report.get("plan_sha256") != approved_plan_sha256:
        raise ValueError("rollback approval hash does not match the source report")
    if source_report.get("status") not in {"applied", "applying"}:
        raise ValueError("rollback source report is not an applied Kafka durability report")
    changes = source_report.get("changes")
    if not isinstance(changes, list):
        raise ValueError("rollback source report has no change list")
    current = capture_plan(
        namespace=str(source_report["namespace"]),
        broker_pod=str(source_report["broker_pod"]),
        desired_min_isr=int(source_report["desired_min_isr"]),
    )
    current_by_name = {item["name"]: item for item in current["inventory"]}
    operations: list[tuple[str, str, int | None]] = []
    for change in changes:
        topic = str(change["topic"])
        if topic not in current_by_name:
            raise ValueError(f"rollback topic no longer exists: {topic}")
        observed = current_by_name[topic]["min_isr_override"]
        previous = change["previous_override"]
        if observed == previous:
            continue
        if observed != change["desired_override"]:
            raise ValueError(f"rollback topic drifted after apply: {topic}")
        operations.append(("delete" if previous is None else "add", topic, previous))
    report = {
        "credentials_in_report": False,
        "recorded_at": utc_now_iso(),
        "schema_version": 1,
        "source_plan_sha256": approved_plan_sha256,
        "source_report": str(source_report.get("report_path", "")),
        "status": "rolling-back",
    }
    write_json_object_atomically(report_path, report)
    if operations:
        _apply_operations(
            operations,
            namespace=str(source_report["namespace"]),
            broker_pod=str(source_report["broker_pod"]),
        )
    after = capture_plan(
        namespace=str(source_report["namespace"]),
        broker_pod=str(source_report["broker_pod"]),
        desired_min_isr=int(source_report["desired_min_isr"]),
    )
    after_by_name = {item["name"]: item for item in after["inventory"]}
    unrestored = [
        str(change["topic"])
        for change in changes
        if after_by_name.get(str(change["topic"]), {}).get("min_isr_override")
        != change["previous_override"]
    ]
    if unrestored:
        raise RuntimeError(
            "Kafka durability rollback did not restore topics: " + ", ".join(unrestored[:10])
        )
    report.update({"after": after, "recorded_at": utc_now_iso(), "status": "rolled-back"})
    write_json_object_atomically(report_path, report)
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", default=DEFAULT_NAMESPACE)
    parser.add_argument("--broker-pod", default=DEFAULT_BROKER_POD)
    parser.add_argument("--desired-min-isr", type=int, default=DEFAULT_DESIRED_MIN_ISR)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--rollback-report", type=Path)
    parser.add_argument("--approved-plan-sha256")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the dry-run-first Kafka topic durability workflow."""

    parser = _parser()
    args = parser.parse_args(argv)
    if args.apply and args.rollback_report:
        parser.error("--apply and --rollback-report are mutually exclusive")
    if (args.apply or args.rollback_report) and not args.approved_plan_sha256:
        parser.error("mutation requires --approved-plan-sha256")
    if (args.apply or args.rollback_report) and args.report is None:
        parser.error("mutation requires --report for durable rollback evidence")

    if args.rollback_report:
        source_report = load_json_object(args.rollback_report)
        source_report["report_path"] = str(args.rollback_report)
        report = rollback_plan(
            source_report,
            approved_plan_sha256=args.approved_plan_sha256,
            report_path=args.report,
        )
    else:
        plan = capture_plan(
            namespace=args.namespace,
            broker_pod=args.broker_pod,
            desired_min_isr=args.desired_min_isr,
        )
        if args.verify and plan["change_count"]:
            raise RuntimeError(
                "Kafka topic durability verification failed: "
                f"{plan['change_count']} topics do not explicitly or implicitly use "
                f"min.insync.replicas={plan['desired_min_isr']}"
            )
        if args.apply:
            report = apply_plan(
                plan,
                approved_plan_sha256=args.approved_plan_sha256,
                report_path=args.report,
            )
        else:
            report = _base_report(plan, status="verified" if args.verify else "planned")
            if args.report:
                write_json_object_atomically(args.report, report)
    print(
        json.dumps(
            {
                "change_count": report.get("change_count", 0),
                "plan_sha256": report.get("plan_sha256"),
                "status": report["status"],
                "topic_count": report.get("topic_count"),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
