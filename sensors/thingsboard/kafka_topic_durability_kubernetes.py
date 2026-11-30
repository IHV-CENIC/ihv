"""Capture and mutate Kafka topic durability state through Kubernetes.

This module owns the checked kubectl/Kafka administrative commands used by the reconciliation
workflow. Output parsing belongs to :mod:`sensors.thingsboard.kafka_topic_durability_state`
and plan construction to :mod:`sensors.thingsboard.kafka_topic_durability_plan`. This module
performs no report persistence or CLI orchestration.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
import re
from typing import Any

from sensors.transport import kubectl_transport
from sensors.thingsboard import kafka_topic_durability_plan as durability_plan
from sensors.thingsboard import kafka_topic_durability_state as durability_state


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_BROKER_POD = "thingsboard-native-kafka-0"
KAFKA_BIN = "/opt/bitnami/kafka/bin"
KAFKA_ADMIN_HEAP_OPTS = "-Xms64m -Xmx256m"

_TOPIC_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def _run_kubectl(args: Sequence[str], *, input_text: str | None = None) -> str:
    """Run one kubectl command through the repository transport owner."""

    return kubectl_transport.run(list(args), input_text=input_text)


def _read_broker_properties(namespace: str, broker_pod: str) -> dict[str, int]:
    """Read the static durability settings from one Kafka broker."""
    return durability_state.parse_broker_properties(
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


def capture_plan(
    *,
    namespace: str = DEFAULT_NAMESPACE,
    broker_pod: str = DEFAULT_BROKER_POD,
    desired_min_isr: int = durability_plan.DEFAULT_DESIRED_MIN_ISR,
    verify_only: bool = False,
) -> dict[str, Any]:
    """Capture live Kafka state and return a validated deterministic plan.

    Args:
        namespace: Kubernetes namespace containing the native Kafka StatefulSet.
        broker_pod: Kafka Pod used for read-only administrative commands.
        desired_min_isr: Required broker and topic minimum in-sync replica count.
        verify_only: Use the read-only prerequisites for a durability check.

    Returns:
        A JSON-compatible plan containing the captured target, complete inventory, proposed
        changes, and approval hash.

    Raises:
        ValueError: If captured state violates the pure three-broker durability contract.
        subprocess.CalledProcessError: If kubectl or a Kafka administrative command fails.
    """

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
    broker_properties = _read_broker_properties(namespace, broker_pod)
    if verify_only:
        for ordinal in range(3):
            pod = f"thingsboard-native-kafka-{ordinal}"
            if (
                pod != broker_pod
                and _read_broker_properties(namespace, pod) != broker_properties
            ):
                raise ValueError(f"Kafka broker durability properties differ on {pod}")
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
    topics = durability_state.parse_topic_descriptions(
        topic_output,
        min_isr_overrides=durability_state.parse_topic_config_overrides(topic_config_output),
    )
    plan = durability_plan.build_plan(
        context=context,
        statefulset=statefulset,
        broker_properties=broker_properties,
        quorum_status=quorum_status,
        topics=topics,
        desired_min_isr=desired_min_isr,
        verify_only=verify_only,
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
        --add-config "{durability_state.TOPIC_CONFIG_KEY}=$value" >/dev/null
      ;;
    delete)
      "$config_command" --bootstrap-server 127.0.0.1:9092 \
        --entity-type topics --entity-name "$topic" --alter \
        --delete-config "{durability_state.TOPIC_CONFIG_KEY}" >/dev/null
      ;;
    *) echo "unsupported Kafka config operation: $operation" >&2; exit 2 ;;
  esac
done
""".strip()


def apply_operations(
    operations: Sequence[tuple[str, str, int | None]],
    *,
    namespace: str,
    broker_pod: str,
) -> None:
    """Apply validated topic configuration operations through one bounded broker process.

    Args:
        operations: Ordered ``(operation, topic, value)`` tuples. ``add`` requires an integer
            value; ``delete`` ignores its value.
        namespace: Kubernetes namespace containing the broker Pod.
        broker_pod: Kafka Pod used for the administrative mutation process.

    Raises:
        ValueError: If a topic name is unsafe or an add operation has no value.
        subprocess.CalledProcessError: If kubectl or the Kafka mutation script fails.
    """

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
