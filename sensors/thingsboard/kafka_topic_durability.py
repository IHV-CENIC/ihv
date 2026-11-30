#!/usr/bin/env python3
"""Plan, apply, verify, and roll back ThingsBoard Kafka topic durability.

This command owns durable reports, guarded mutation sequencing, and CLI behavior. Pure plan
policy and Kubernetes effects live in direct sibling modules.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import json
from pathlib import Path
from typing import Any

from sensors.thingsboard import kafka_topic_durability_kubernetes as durability_kubernetes
from sensors.thingsboard import kafka_topic_durability_plan as durability_plan
from common.io.json_helpers import load_json_object, write_json_object_atomically
from common.values.time_helpers import utc_now_iso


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
        plan: Current live plan from the Kubernetes capture owner.
        approved_plan_sha256: Operator-approved hash of the complete plan inventory.
        report_path: Durable report path written before and after mutation.

    Returns:
        The final applied or already-compliant report.

    Raises:
        ValueError: If the plan is verification-only or the approval or resume state differs.
        RuntimeError: If post-apply readback still requires topic changes.
    """

    if plan.get("verification_only"):
        raise ValueError("cannot apply a verification-only Kafka durability plan")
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
            "sensors.thingsboard.kafka_topic_durability",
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
        durability_kubernetes.apply_operations(
            operations,
            namespace=str(plan["namespace"]),
            broker_pod=str(plan["broker_pod"]),
        )
    after = durability_kubernetes.capture_plan(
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
    current = durability_kubernetes.capture_plan(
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
        durability_kubernetes.apply_operations(
            operations,
            namespace=str(source_report["namespace"]),
            broker_pod=str(source_report["broker_pod"]),
        )
    after = durability_kubernetes.capture_plan(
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
    parser.add_argument("--namespace", default=durability_kubernetes.DEFAULT_NAMESPACE)
    parser.add_argument("--broker-pod", default=durability_kubernetes.DEFAULT_BROKER_POD)
    parser.add_argument(
        "--desired-min-isr", type=int, default=durability_plan.DEFAULT_DESIRED_MIN_ISR
    )
    parser.add_argument("--report", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--rollback-report", type=Path)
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
        plan = durability_kubernetes.capture_plan(
            namespace=args.namespace,
            broker_pod=args.broker_pod,
            desired_min_isr=args.desired_min_isr,
            verify_only=args.verify,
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
