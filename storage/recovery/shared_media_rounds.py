"""Plan and optionally launch reader Jobs for a live coordinated mirror writer."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime, timedelta
import json
from math import floor
from pathlib import Path
import re
from subprocess import CalledProcessError, TimeoutExpired, run
from typing import Any

from storage.recovery import shared_media_verification as verification
from storage.recovery.shared_media_schedule import _claim_uid


_SCHEDULED = "batch.kubernetes.io/cronjob-scheduled-timestamp"
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_REQUEST_BUDGET_SECONDS = 15
_MAX_RELAY_RECORD_BYTES = 1024**2


def _contains(actual: object, expected: object) -> bool:
    """Match a reviewed manifest while tolerating Kubernetes default fields."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _contains(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(_contains(a, b) for a, b in zip(actual, expected, strict=True))
        )
    return type(actual) is type(expected) and actual == expected


def _accepts_template(actual: dict, expected: dict) -> bool:
    pod = actual["template"]["spec"]
    return not any(
        pod.get(key)
        for key in (
            "initContainers",
            "ephemeralContainers",
            "hostPID",
            "hostIPC",
            "hostNetwork",
        )
    ) and _contains(actual, expected)


def _read_record(path: Path) -> Any:
    with verification._read(path) as stream:
        data = stream.read(_MAX_RELAY_RECORD_BYTES + 1)
    if len(data) > _MAX_RELAY_RECORD_BYTES:
        raise ValueError(f"Relay record is too large: {path}.")
    return json.loads(data)


def _ready_round(session: Path) -> tuple[int, dict] | None:
    if session.is_symlink():
        raise ValueError("The relay session must not be a symbolic link.")
    finished = session / "finished.json"
    if finished.exists() or finished.is_symlink():
        if _read_record(finished) is not True:
            raise ValueError("The mirror writer closed without a successful proof.")
        return None
    latest = None
    for number in range(1, verification.MAX_VERIFICATION_PASSES + 1):
        directory = session / str(number)
        if directory.is_symlink():
            raise ValueError("The proof round must not be a symbolic link.")
        ready = directory / "ready.json"
        if not ready.exists() and not ready.is_symlink():
            return latest
        latest = number, _read_record(ready)
    return latest


def _has_reports(directory: Path, role: str, count: int) -> bool:
    paths = [directory / f"{role}-{index}.report" for index in range(count)]
    if any(path.is_symlink() or (path.exists() and not path.is_file()) for path in paths):
        raise ValueError("Expected regular files for the published proof reports.")
    return all(path.is_file() for path in paths)


def _spec(cron: dict) -> dict:
    return cron["spec"]["jobTemplate"]["spec"]


def _option(worker: dict, name: str) -> str:
    args = worker["args"]
    if args.count(name) != 1:
        raise ValueError(f"Expected one {name} in the reviewed worker arguments.")
    return args[args.index(name) + 1]


def _remaining_seconds(deadline: datetime, now: datetime) -> int:
    return floor((deadline - now).total_seconds()) - _REQUEST_BUDGET_SECONDS


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _one_round_job(
    template: dict,
    writer: dict,
    round_number: int,
    minute: str,
    deadline: datetime,
    remaining: int,
) -> dict:
    prefix = f"{template['metadata']['name']}-r{round_number}"
    name = f"{prefix}-{minute}"
    if not _DNS_LABEL.fullmatch(name):
        raise ValueError("The reader Job name is not a valid Kubernetes label.")
    metadata = writer["metadata"]
    spec = deepcopy(_spec(template))
    spec["activeDeadlineSeconds"] = min(spec["activeDeadlineSeconds"], remaining)
    (worker,) = spec["template"]["spec"]["containers"]
    argv = worker["args"]
    argv[argv.index("--verification-cronjob") + 1] = prefix
    argv.extend(["--proof-round", str(round_number), "--proof-deadline", deadline.isoformat()])
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": metadata["namespace"],
            "labels": template["metadata"]["labels"],
            "ownerReferences": [
                {
                    "apiVersion": "batch/v1",
                    "kind": "Job",
                    "name": metadata["name"],
                    "uid": metadata["uid"],
                    "controller": True,
                }
            ],
        },
        "spec": spec,
    }


def plan_reader_jobs(
    schedule: dict,
    writer: dict,
    writer_uid: str,
    claims: list[dict],
    relay: Path,
    *,
    now: datetime,
) -> list[dict]:
    """Derive deterministic Jobs only for missing proofs in the published round."""
    writer_cron, west_cron, east_cron = schedule["items"]
    namespace = writer_cron["metadata"]["namespace"]
    prefix = writer_cron["metadata"]["name"]
    meta = writer["metadata"]
    if (
        not writer_uid
        or writer["kind"] != "Job"
        or meta["uid"] != writer_uid
        or meta["namespace"] != namespace
        or not any(
            owner["kind"] == "CronJob" and owner["name"] == prefix and owner.get("controller")
            for owner in meta.get("ownerReferences", [])
        )
        or not _accepts_template(writer["spec"], _spec(writer_cron))
    ):
        raise ValueError("The writer Job identity or reviewed specification differs.")
    state = writer.get("status", {})
    if (
        meta.get("deletionTimestamp")
        or any(
            item["type"] in {"Complete", "Failed"} and item["status"] == "True"
            for item in state.get("conditions", [])
        )
        or state.get("active", 0) != 1
    ):
        return []
    started = datetime.fromisoformat(state["startTime"])
    deadline = started + timedelta(seconds=writer["spec"]["activeDeadlineSeconds"])
    remaining = _remaining_seconds(deadline, now)
    if not started <= now or remaining <= 0 or writer["spec"].get("suspend"):
        return []
    minute = meta["name"].removeprefix(f"{prefix}-")
    slot = datetime.fromisoformat(meta["annotations"][_SCHEDULED])
    if slot.timestamp() != int(minute) * 60:
        raise ValueError("The writer Job name and scheduled minute differ.")

    pod = _spec(writer_cron)["template"]["spec"]
    (worker,) = pod["containers"]
    claim_names = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in pod["volumes"]
        if "persistentVolumeClaim" in volume
    }
    west = _claim_uid(claims, namespace, claim_names["source"])
    east = _claim_uid(claims, namespace, claim_names["mirror"])
    if west != _option(worker, "--west-claim") or east != _option(worker, "--east-claim"):
        raise ValueError("A live claim UID differs from the reviewed writer.")

    run_id = verification.scheduled_session(meta["name"], prefix, namespace, east)
    session = relay.resolve(strict=True) / run_id
    selected = _ready_round(session)
    if selected is None:
        return []
    round_number, assignments = selected
    binding = _read_record(session / "binding.json")
    if (
        not isinstance(binding, list)
        or len(binding) != 4
        or binding[:2] != [run_id, east]
        or binding[3] != writer_uid
    ):
        raise ValueError("The relay binding differs from the writer and destination.")
    if not isinstance(assignments, dict) or assignments.keys() != {"west", "east"}:
        raise ValueError("The published assignment has unexpected reader roles.")

    jobs = []
    for role, reader, claim in (("west", west_cron, west), ("east", east_cron, east)):
        reader_spec = _spec(reader)
        reader_pod = reader_spec["template"]["spec"]
        (reader_worker,) = reader_pod["containers"]
        count = reader_spec["completions"]
        data = "source" if role == "west" else "mirror"
        reader_claims = {
            volume["name"]: volume["persistentVolumeClaim"]["claimName"]
            for volume in reader_pod["volumes"]
            if "persistentVolumeClaim" in volume
        }
        if (
            reader["metadata"]["namespace"] != namespace
            or reader_pod["automountServiceAccountToken"] is not False
            or reader_claims != {name: claim_names[name] for name in {data, "mirror"}}
            or reader_worker["image"] != worker["image"]
            or reader_worker["command"] != [*worker["command"][:-1], "read-shards"]
            or reader_worker["volumeMounts"]
            != [
                {"name": data, "mountPath": "/source", "readOnly": True},
                {
                    "name": "mirror",
                    "mountPath": "/verification",
                    "subPath": f"{verification.CONTROL}/verification",
                },
                {"name": "temporary", "mountPath": "/tmp"},
            ]
            or reader_spec["completionMode"] != "Indexed"
            or reader_spec["parallelism"] != count
            or _option(reader_worker, "--proof-role") != role
            or _option(reader_worker, "--claim-uid") != claim
            or _option(reader_worker, "--east-claim") != east
            or count != int(_option(worker, f"--{role}-readers"))
            or len(assignments[role]) != count
            or any(
                item["claim"] != claim or not verification.SHA256.fullmatch(item["pin"])
                for item in assignments[role]
            )
        ):
            raise ValueError(
                "The reader template or published assignment differs from the writer."
            )
        if any(
            not _has_reports(session / str(previous), role, count)
            for previous in range(1, round_number)
        ):
            raise ValueError("An earlier round is missing published reports.")
        if not _has_reports(session / str(round_number), role, count):
            jobs.append(
                _one_round_job(reader, writer, round_number, minute, deadline, remaining)
            )
    return jobs


def _kubectl(
    context: str, namespace: str, *args: str, body: dict | None = None
) -> dict | None:
    result = run(
        ["kubectl", "--context", context, "--request-timeout=10s", "-n", namespace, *args],
        input=json.dumps(body) if body is not None else None,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def _condition(job: dict, condition: str) -> bool:
    return any(
        row["type"] == condition and row["status"] == "True"
        for row in job.get("status", {}).get("conditions", [])
    )


def _earlier_readers_complete(context: str, schedule: dict, job: dict) -> bool:
    meta = job["metadata"]
    namespace = meta["namespace"]
    (owner,) = meta["ownerReferences"]
    minute = owner["name"].rsplit("-", 1)[1]
    (worker,) = job["spec"]["template"]["spec"]["containers"]
    number = int(_option(worker, "--proof-round"))
    for previous in range(1, number):
        for reader in schedule["items"][1:]:
            name = f"{reader['metadata']['name']}-r{previous}-{minute}"
            current = _kubectl(
                context, namespace, "get", "job", name, "--ignore-not-found", "-o", "json"
            )
            if current is None:
                continue
            if not _contains(current["metadata"], {"ownerReferences": [owner]}):
                raise ValueError(f"Earlier reader Job {name} has a different writer.")
            if _condition(current, "Failed"):
                raise ValueError(f"Earlier reader Job {name} failed.")
            if not _condition(current, "Complete"):
                return False
    return True


def _launch(
    context: str, namespace: str, job: dict, *, clock: Callable[[], datetime] = _utc_now
) -> tuple[dict, bool] | None:
    expected = job["metadata"]
    name = expected["name"]
    (worker,) = job["spec"]["template"]["spec"]["containers"]
    cutoff = datetime.fromisoformat(_option(worker, "--proof-deadline"))
    lookup = ("get", "job", name, "--ignore-not-found", "-o", "json")
    current = _kubectl(context, namespace, *lookup)
    if current is None:
        remaining = _remaining_seconds(cutoff, clock())
        if remaining <= 0:
            return None
        duration = min(job["spec"]["activeDeadlineSeconds"], remaining)
        submitted = {**job, "spec": {**job["spec"], "activeDeadlineSeconds": duration}}
        try:
            current = _kubectl(
                context, namespace, "create", "-f", "-", "-o", "json", body=submitted
            )
        except (CalledProcessError, TimeoutExpired):
            current = _kubectl(context, namespace, *lookup)
            if current is None:
                raise
    template = {
        key: value for key, value in job["spec"].items() if key != "activeDeadlineSeconds"
    }
    if (
        current is None
        or current["kind"] != "Job"
        or not _contains(current["metadata"], expected)
        or not _accepts_template(current["spec"], template)
    ):
        raise ValueError(f"Existing reader Job {name} differs from the reviewed launch.")
    started = datetime.fromisoformat(
        current.get("status", {}).get("startTime") or current["metadata"]["creationTimestamp"]
    )
    seconds = current["spec"].get("activeDeadlineSeconds")
    if type(seconds) is not int or not 0 < seconds <= (cutoff - started).total_seconds():
        raise ValueError(f"Reader Job {name} exceeds the writer's deadline.")
    if _condition(current, "Failed"):
        raise ValueError(f"Reader Job {name} already failed.")
    observed = {**job, "spec": {**template, "activeDeadlineSeconds": seconds}}
    return observed, _condition(current, "Complete")


def main() -> None:
    """Run one reconciliation for a scheduled writer from its mounted relay."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True)
    parser.add_argument("--schedule", type=Path, required=True)
    parser.add_argument("--writer-job", required=True)
    parser.add_argument("--writer-uid", required=True)
    parser.add_argument("--relay-root", type=Path, required=True)
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args()
    try:
        schedule = json.loads(args.schedule.read_bytes())
        namespace = schedule["items"][0]["metadata"]["namespace"]

        def current_plan() -> list[dict]:
            writer = _kubectl(
                args.context, namespace, "get", "job", args.writer_job, "-o", "json"
            )
            claims = _kubectl(args.context, namespace, "get", "pvc", "-o", "json")
            if writer is None or claims is None:
                raise ValueError("The writer or live claims are unavailable.")
            return plan_reader_jobs(
                schedule,
                writer,
                args.writer_uid,
                claims["items"],
                args.relay_root,
                now=datetime.now(UTC),
            )

        expected = current_plan()
        if args.launch:
            acknowledged = []
            for initial in expected:
                name = initial["metadata"]["name"]
                if not _earlier_readers_complete(args.context, schedule, initial):
                    continue
                job = next(
                    (item for item in current_plan() if item["metadata"]["name"] == name), None
                )
                if job is not None:
                    result = _launch(args.context, namespace, job)
                    if result is None:
                        continue
                    observed, completed = result
                    if completed and any(
                        item["metadata"]["name"] == name for item in current_plan()
                    ):
                        raise ValueError(f"Reader Job {name} completed without its reports.")
                    acknowledged.append(observed)
            expected = acknowledged
    except CalledProcessError as error:
        parser.error(error.stderr.strip() or str(error))
    except (OSError, TimeoutExpired, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": expected}, indent=2))


if __name__ == "__main__":
    main()
