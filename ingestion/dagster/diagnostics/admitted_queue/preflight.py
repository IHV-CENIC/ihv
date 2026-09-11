"""Verify image admission against isolated live S3 keys and an ephemeral Dagster instance."""

import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import Mock, patch
from dagster._core.workspace.context import BaseWorkspaceRequestContext
from dagster import DagsterInstance, job, DagsterRunStatus
from dagster._core.remote_origin import (
    RegisteredCodeLocationOrigin,
    RemoteRepositoryOrigin,
    RemoteJobOrigin,
)
from dagster._core.run_coordinator.base import SubmitRunContext
from dagster._utils.tags import TagConcurrencyLimitsCounter
from ingestion.dagster import dagster_report_queue as q
from ingestion.dagster import dagster_report_coordination as coordination
from storage.scripts.s3_operation_lock import acquire_operation_lock, release_operation_lock


def run_preflight(lock_key: str) -> None:
    """Exercise admission and cleanup using one newly generated S3 lock key."""

    with patch.dict(os.environ, {"IHV_MEDIA_OPERATION_LOCK_KEY": lock_key}):
        store = q.report_lock_store()

        try:
            lease = acquire_operation_lock(
                store,
                operation="fixture-upload",
                owner="isolated-preflight",
                wait_seconds=10,
                lease_seconds=60,
                poll_seconds=1,
                hold_until_release=True,
            )
            with DagsterInstance.ephemeral() as instance:
                coordinator = q.MediaReportRunCoordinator()
                coordinator.register_instance(instance)
                definition = job(name="operator_review_table_job")(lambda: None)
                run = instance.create_run_for_job(
                    definition,
                    remote_job_origin=RemoteJobOrigin(
                        RemoteRepositoryOrigin(
                            RegisteredCodeLocationOrigin("fixture"), "repository"
                        ),
                        definition.name,
                    ),
                )
                run = coordinator.submit_run(
                    SubmitRunContext(run, Mock(spec=BaseWorkspaceRequestContext))
                )
                assert q.advance_report_queue(instance, store, datetime.now(timezone.utc)) == 0
                waiting = instance.get_run_by_id(run.run_id)
                assert waiting is not None
                limits = coordinator.get_run_queue_config().tag_concurrency_limits
                assert TagConcurrencyLimitsCounter(limits, []).is_blocked(waiting)
                assert waiting.status == DagsterRunStatus.QUEUED
                release_operation_lock(store, lease.token)
                time.sleep(3)
                assert q.advance_report_queue(instance, store, datetime.now(timezone.utc)) == 1
                admitted = instance.get_run_by_id(run.run_id)
                assert admitted is not None
                assert not TagConcurrencyLimitsCounter(limits, []).is_blocked(admitted)
                ctx = SimpleNamespace(
                    run_id=run.run_id, dagster_run=admitted, log=logging.getLogger("fixture")
                )
                token = coordination.acquire_report_operation_lock(ctx, "fixture-report")
                assert token == admitted.tags[q.TOKEN_TAG]
                deadline = datetime.fromisoformat(admitted.tags[q.START_DEADLINE_TAG])
                assert 3500 < (deadline - datetime.now(timezone.utc)).total_seconds() <= 3600

                class DelayedClock:
                    @staticmethod
                    def now(tz):
                        return deadline

                with patch.object(coordination, "datetime", DelayedClock):
                    try:
                        coordination.acquire_report_operation_lock(ctx, "delayed-report")
                    except RuntimeError as exc:
                        assert "run-slot queue deadline" in str(exc)
                    else:
                        raise AssertionError("Delayed worker acquired inventory")
                q.advance_report_queue(instance, store, deadline)
                failed = instance.get_run_by_id(run.run_id)
                assert failed is not None and failed.status == DagsterRunStatus.FAILURE
                assert store.list(), "Unverified workers released their ticket"
                q.advance_report_queue(
                    instance, store, datetime.now(timezone.utc), q.report_writers_stopped
                )
                assert not store.list()
                print(
                    json.dumps(
                        {
                            "queued_without_worker": True,
                            "live_s3_admission": True,
                            "step_ticket_validated": True,
                            "terminal_cleanup_verified": True,
                            "run_slot_wait_seconds": q.RUN_SLOT_WAIT_SECONDS,
                            "delayed_worker_rejected": True,
                            "queued_run_timed_out": True,
                            "fixture_run": run.run_id,
                        }
                    ),
                    flush=True,
                )
        finally:
            for candidate in store.list():
                release_operation_lock(store, candidate["token"])


def main(argv: list[str] | None = None) -> int:
    """Preview the isolated fixture or run it when explicitly selected."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-prefix", default="IHV_UPLOAD/_coordination/tests/admission")
    parser.add_argument(
        "--apply", action="store_true", help="Create live S3 fixture locks and run the checks"
    )
    args = parser.parse_args(argv)
    if not args.lock_prefix.strip() or args.lock_prefix.endswith("/"):
        parser.error("--lock-prefix must be nonempty and must not end in /")
    lock_key = args.lock_prefix + "-" + str(uuid4())
    if not args.apply:
        print(
            json.dumps(
                {
                    "apply": False,
                    "lock_key": lock_key,
                    "checks": [
                        "inventory admission",
                        "delayed worker rejection",
                        "terminal cleanup",
                    ],
                }
            )
        )
        return 0
    run_preflight(lock_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
