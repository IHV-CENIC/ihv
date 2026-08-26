#!/usr/bin/env python3
"""Plan, apply, verify, and roll back ThingsBoard Kafka topic durability.

This command owns live Kubernetes/Kafka transport, durable reports, mutation sequencing, and
CLI behavior. Pure parsing, cluster-policy validation, and deterministic plan construction live
in :mod:`dashboard.thingsboard.kafka_topic_durability_plan`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import json
from pathlib import Path
import re
from typing import Any

from dashboard import kubectl_transport
from dashboard.thingsboard import kafka_topic_durability_plan as durability_plan
from scripts.json_helpers import load_json_object, write_json_object_atomically
from scripts.time_helpers import utc_now_iso


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_BROKER_POD = "thingsboard-native-kafka-0"
KAFKA_BIN = "/opt/bitnami/kafka/bin"
KAFKA_ADMIN_HEAP_OPTS = "-Xms64m -Xmx256m"

_TOPIC_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def _run_kubectl(args: Sequence[str], *, input_text: str | None = None) -> str:
    """Run one kubectl command through the repository transport owner."""

    return kubectl_transport.run(list(args), input_text=input_text)


def capture_plan(
    *,
    namespace: str = DEFAULT_NAMESPACE,
    broker_pod: str = DEFAULT_BROKER_POD,
    desired_min_isr: int = durability_plan.DEFAULT_DESIRED_MIN_ISR,
) -> dict[str, Any]:
    """Capture live Kafka state and return a validated deterministic plan.

    Args:
        namespace: Kubernetes namespace containing the native Kafka StatefulSet.
        broker_pod: Kafka Pod used for read-only administrative commands.
        desired_min_isr: Required broker and topic minimum in-sync replica count.

    Returns:
        A JSON-compatible plan containing the captured target, complete inventory, proposed
        changes, and approval hash.

    Raises:
        ValueError: If captured state violates the pure three-broker durability contract.
        RuntimeError: If kubectl execution fails.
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
    broker_properties = durability_plan.parse_broker_properties(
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
    topics = durability_plan.parse_topic_descriptions(
        topic_output,
        min_isr_overrides=durability_plan.parse_topic_config_overrides(topic_config_output),
    )
    plan = durability_plan.build_plan(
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
        --add-config "{durability_plan.TOPIC_CONFIG_KEY}=$value" >/dev/null
      ;;
    delete)
      "$config_command" --bootstrap-server 127.0.0.1:9092 \
        --entity-type topics --entity-name "$topic" --alter \
        --delete-config "{durability_plan.TOPIC_CONFIG_KEY}" >/dev/null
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
    """Apply validated topic configuration operations through one bounded broker process."""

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
    """Add stable report metadata to a captured plan."""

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
    """Validate and return an interrupted apply report without losing rollback scope.

    Args:
        report_path: Existing durable apply-report path.
        plan: Newly captured live plan.

    Returns:
        The original interrupted report, or ``None`` when no applying report exists.

    Raises:
        ValueError: If the target, rollback scope, topic inventory, or observed overrides have
            drifted beyond the resumable states.
    """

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
    """Persist rollback state, apply the exact approved plan, and verify readback.

    Args:
        plan: Current live plan from :func:`capture_plan`.
        approved_plan_sha256: Operator-approved hash of the complete plan inventory.
        report_path: Durable report path written before and after mutation.

    Returns:
        The final applied or already-compliant report.

    Raises:
        ValueError: If plan approval or interrupted-apply state does not match.
        RuntimeError: If post-apply readback still requires topic changes.
    """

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
    """Restore every exact pre-apply override retained by an approved report.

    Args:
        source_report: Durable applied or interrupted apply report.
        approved_plan_sha256: Operator-approved source plan hash.
        report_path: Separate durable rollback-report path.

    Returns:
        The final rolled-back report.

    Raises:
        ValueError: If the source report, approval, topic set, or current overrides have
            drifted.
        RuntimeError: If post-rollback readback does not match every retained prior override.
    """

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
    """Build the dry-run-first reconciliation CLI parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", default=DEFAULT_NAMESPACE)
    parser.add_argument("--broker-pod", default=DEFAULT_BROKER_POD)
    parser.add_argument(
        "--desired-min-isr", type=int, default=durability_plan.DEFAULT_DESIRED_MIN_ISR
    )
    parser.add_argument("--report", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--rollback-report", type=Path)
    parser.add_argument("--approved-plan-sha256")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the dry-run-first Kafka topic durability workflow.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Zero after the requested plan, verification, apply, or rollback completes.

    Raises:
        ValueError: If captured state or approval evidence is unsafe.
        RuntimeError: If mutation readback does not settle at the requested state.
    """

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
