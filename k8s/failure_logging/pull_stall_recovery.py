"""End, replace, or report a Pod whose image pull stalled, by the outcome of its workload.

From December 28 to 31 pulls stalled on a few nodes for three days. containerd cancelled each
pull after 5 minutes without progress, and the kubelet tried again on the same node and stalled
again (``tmp/tasks/dev/pull-stalls-0101/README.md``). A Pod that waits for its image has run
none of its containers, so a new Pod repeats no work.

A container of a Pending Pod stalls in one of two ways:

- ``verdict``: the kubelet reports ``ErrImagePull`` or ``ImagePullBackOff`` with a transient
  message (``common.values.image_pull``), such as the cancel of containerd.
- ``budget``: the first ``Pulling`` event of its image is older than the pull budget of the
  image (``k8s.images.pull_budget``), and no ``Pulled`` event of the image came after it.

The outcome follows our decision of January 1, 2027. The Pod label
``ihv.io/pull-stall-outcome`` (``end-run``, ``replace``, or ``report``) overrides it:

- ``end-run``: a CronJob that runs 24 times a day or more. Its next run comes soon. The first
  lost run stays quiet: the recovery deletes its Job. When the run before it did not succeed
  either, the recovery sets the Job deadline to 1 s instead, so the Job fails at once and
  ``IHVCronJobRunFailed`` fires.
- ``replace``: another CronJob, or a Deployment. The recovery evicts the Pod. The Pod failure
  policy of a Job ignores an eviction, so the Job makes a new Pod, and a ReplicaSet does the
  same. A Job without that policy and without a try left would fail, so its stall is
  reported. A Job or ReplicaSet gets at most ``MAX_REPLACEMENTS`` evictions, which its
  annotation ``ihv.io/pull-stall-replacements`` counts. Then its next stall is reported. The
  scheduler can put the new Pod on the same node, and then the cap ends the replacements.
- ``report``: any other Pod, such as a StatefulSet, a database cluster, or a Job without a
  CronJob, like a Dagster run. The recovery changes nothing, and ``IHVPodImagePullStalled``
  alerts.

When the stalls of one run are on ``WIDE_NODES`` nodes or more, the fault is more likely the
registry than the nodes, so the run changes nothing and reports each stall. A run changes at
most ``MAX_ACTIONS`` Pods. Before a change, each stall gets an evidence bundle in the
failure-log bucket under ``pull-stall/<namespace>/<pod>/<time>/``: the Pod, its events, and the
decision.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
from typing import Any, Protocol

from common.values.image_pull import IMAGE_PULL_WAITING_REASONS, transient_image_pull_message
from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.failure_logging.failure_log_upload import (
    BundleStore,
    S3Uploader,
    bundle_receipt,
    publish_bundle,
)
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.images.pull_budget import image_pull_budget_seconds, load_sizes
from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

OUTCOME_LABEL = "ihv.io/pull-stall-outcome"
REPLACEMENTS_ANNOTATION = "ihv.io/pull-stall-replacements"
SCHEDULED_ANNOTATION = "batch.kubernetes.io/cronjob-scheduled-timestamp"
OUTCOMES = ("end-run", "replace", "report")
FREQUENT_RUNS_PER_DAY = 24
MAX_REPLACEMENTS = 2
MAX_ACTIONS = 6
WIDE_NODES = 4
# The run before counts as lost when the last success is older than 1.5 intervals before the
# scheduled time of this run.
LOST_RUN_INTERVALS = 1.5
MERGE_PATCH = "application/merge-patch+json"


class _Client(Protocol):
    def request(
        self,
        path: str,
        *,
        method: str = ...,
        query: Mapping[str, str] | None = ...,
        payload: Mapping[str, Any] | None = ...,
        content_type: str | None = ...,
    ) -> Any: ...


@dataclass(frozen=True)
class Stall:
    """One container of a Pending Pod whose image pull stalled.

    Attributes:
        namespace: Namespace of the Pod.
        pod: Name of the Pod.
        container: Name of the container, or of the init container.
        image: Image reference of the container, as the Pod spec writes it.
        node: Node of the Pod, or an empty text before scheduling.
        signal: ``verdict`` or ``budget``.
        detail: The waiting message, or the seconds of the pull and its budget.
        pulling_since: Time of the first ``Pulling`` event of the image, when events keep it.
    """

    namespace: str
    pod: str
    container: str
    image: str
    node: str
    signal: str
    detail: str
    pulling_since: str = ""


@dataclass(frozen=True)
class Decision:
    """What the recovery does with one stalled Pod, and why.

    Attributes:
        stall: The first stalled container of the Pod.
        outcome: ``end-run``, ``replace``, or ``report``.
        action: ``delete-job``, ``fail-job``, ``evict``, or ``none``.
        reason: Why the outcome and the action apply.
        owner: ``Kind/name`` of the Job or ReplicaSet, or an empty text.
        workload: ``Kind/name`` of the CronJob or Deployment, or an empty text.
        done: Whether the change went through; ``False`` in a dry run and for ``none``.
        error: The error of a failed change.
    """

    stall: Stall
    outcome: str
    action: str
    reason: str
    owner: str = ""
    workload: str = ""
    done: bool = False
    error: str = ""


@dataclass
class Owners:
    """The controllers of one Pod, read once per run.

    Attributes:
        job: The Job of the Pod, when a Job controls it.
        cronjob: The CronJob of that Job, when one controls it.
        replicaset: The ReplicaSet of the Pod, when one controls it.
        deployment: The name of the Deployment of that ReplicaSet, when one controls it.
    """

    job: dict[str, Any] | None = None
    cronjob: dict[str, Any] | None = None
    replicaset: dict[str, Any] | None = None
    deployment: str = ""


def _field_count(field_text: str, low: int, high: int) -> int:
    """Return how many values one cron field allows between ``low`` and ``high``."""
    values: set[int] = set()
    for part in field_text.split(","):
        base, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if base in {"*", "?"}:
            start, stop = low, high
        elif "-" in base:
            first, last = base.split("-", 1)
            start, stop = int(first), int(last)
        else:
            start = int(base)
            stop = high if step_text else start
        values.update(range(start, stop + 1, step))
    return len(values)


def runs_per_day(schedule: str) -> int:
    """Return how many runs a CronJob schedule starts on a day that it runs.

    Only the minute and hour fields count, so ``*/15 * * * 1`` gives 96. ``@hourly`` gives 24.
    """
    macros = {"@hourly": 24, "@daily": 1, "@midnight": 1, "@weekly": 1, "@monthly": 1}
    text = schedule.strip()
    if text in macros:
        return macros[text]
    fields = text.split()
    if len(fields) < 2:
        return 1
    return _field_count(fields[0], 0, 59) * _field_count(fields[1], 0, 23)


def _time(value: Any) -> datetime | None:
    """Return an aware time from an RFC 3339 text, or ``None``."""
    if not value:
        return None
    try:
        return parse_aware_rfc3339_utc(str(value))
    except ValueError:
        return None


def _event_time(event: Mapping[str, Any], key: str) -> datetime | None:
    """Return the first or last time of an event, with the fallbacks of newer events."""
    return (
        _time(event.get(key))
        or _time(event.get("eventTime"))
        or _time((event.get("metadata") or {}).get("creationTimestamp"))
    )


def _pulling_since(events: Sequence[Mapping[str, Any]], image: str) -> datetime | None:
    """Return when the kubelet began to pull ``image``, or ``None`` after it pulled it."""
    quoted = f'"{image}"'
    started = [
        time
        for event in events
        if event.get("reason") == "Pulling" and quoted in str(event.get("message") or "")
        for time in [_event_time(event, "firstTimestamp")]
        if time is not None
    ]
    if not started:
        return None
    first = min(started)
    pulled = [
        time
        for event in events
        if event.get("reason") == "Pulled" and quoted in str(event.get("message") or "")
        for time in [_event_time(event, "lastTimestamp")]
        if time is not None and time >= first
    ]
    return None if pulled else first


def _failed_pull_message(events: Sequence[Mapping[str, Any]], image: str) -> str:
    """Return the newest failed-pull message of ``image`` in the events of a Pod."""
    quoted = f'"{image}"'
    failed = [
        event
        for event in events
        if event.get("reason") in {"Failed", "BackOff"}
        and quoted in str(event.get("message") or "")
    ]
    failed.sort(
        key=lambda event: (
            _event_time(event, "lastTimestamp") or datetime.min.replace(tzinfo=timezone.utc)
        )
    )
    return str(failed[-1].get("message") or "") if failed else ""


def find_stalls(
    pod: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    sizes: Mapping[str, int],
    now: datetime,
) -> list[Stall]:
    """Return the stalled containers of one Pod, init containers first.

    A Pod that is not Pending, or that is being deleted, has no stall.
    """
    status = pod.get("status") or {}
    metadata = pod.get("metadata") or {}
    if status.get("phase") != "Pending" or metadata.get("deletionTimestamp"):
        return []
    spec = pod.get("spec") or {}
    images = {
        container["name"]: container.get("image", "")
        for container in (spec.get("initContainers") or []) + (spec.get("containers") or [])
    }
    statuses = (status.get("initContainerStatuses") or []) + (
        status.get("containerStatuses") or []
    )
    stalls: list[Stall] = []
    for container_status in statuses:
        waiting = (container_status.get("state") or {}).get("waiting")
        if not waiting:
            continue
        name = container_status.get("name", "")
        image = images.get(name) or container_status.get("image", "")
        reason = str(waiting.get("reason") or "")
        since = _pulling_since(events, image)
        base = Stall(
            namespace=str(metadata.get("namespace", "")),
            pod=str(metadata.get("name", "")),
            container=name,
            image=image,
            node=str(spec.get("nodeName") or ""),
            signal="",
            detail="",
            pulling_since=since.isoformat() if since else "",
        )
        if reason in IMAGE_PULL_WAITING_REASONS:
            message = str(waiting.get("message") or "")
            message = (
                message
                if transient_image_pull_message(message)
                else (_failed_pull_message(events, image) or message)
            )
            if transient_image_pull_message(message):
                stalls.append(replace(base, signal="verdict", detail=f"{reason}: {message}"))
            continue
        if since is None:
            continue
        elapsed = int((now - since).total_seconds())
        budget = image_pull_budget_seconds(image, sizes)
        if elapsed > budget:
            stalls.append(
                replace(
                    base, signal="budget", detail=f"pulling for {elapsed} s, budget {budget} s"
                )
            )
    return stalls


def _controller(metadata: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Return the controller reference of an object, or ``None``."""
    for reference in metadata.get("ownerReferences") or []:
        if reference.get("controller"):
            return reference
    return None


def read_owners(
    client: _Client, namespace: str, pod: Mapping[str, Any], cache: dict[str, Any]
) -> Owners:
    """Read the Job and CronJob, or the ReplicaSet and Deployment, of a Pod."""

    def get(path: str) -> dict[str, Any] | None:
        if path not in cache:
            try:
                cache[path] = client.request(path)
            except Exception as error:  # noqa: BLE001 - a missing owner means report only.
                cache[path] = None
                print(f"Could not read {path}: {error}", file=sys.stderr, flush=True)
        return cache[path]

    owners = Owners()
    reference = _controller(pod.get("metadata") or {})
    if reference is None:
        return owners
    name = str(reference.get("name", ""))
    if reference.get("kind") == "Job":
        owners.job = get(f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}")
        parent = _controller((owners.job or {}).get("metadata") or {})
        if parent is not None and parent.get("kind") == "CronJob":
            owners.cronjob = get(
                f"/apis/batch/v1/namespaces/{namespace}/cronjobs/{parent.get('name', '')}"
            )
    elif reference.get("kind") == "ReplicaSet":
        owners.replicaset = get(f"/apis/apps/v1/namespaces/{namespace}/replicasets/{name}")
        parent = _controller((owners.replicaset or {}).get("metadata") or {})
        if parent is not None and parent.get("kind") == "Deployment":
            owners.deployment = str(parent.get("name", ""))
    return owners


def _name(obj: Mapping[str, Any] | None) -> str:
    return str(((obj or {}).get("metadata") or {}).get("name", ""))


def previous_run_lost(job: Mapping[str, Any], cronjob: Mapping[str, Any]) -> bool:
    """Return whether the run before this Job also failed to succeed.

    The run before counts as lost when the last success of the CronJob is older than
    ``LOST_RUN_INTERVALS`` intervals before the scheduled time of this Job, or when there is
    none.
    """
    scheduled = _time(
        ((job.get("metadata") or {}).get("annotations") or {}).get(SCHEDULED_ANNOTATION)
    )
    scheduled = scheduled or _time((job.get("metadata") or {}).get("creationTimestamp"))
    last = _time((cronjob.get("status") or {}).get("lastSuccessfulTime"))
    if scheduled is None:
        return False
    if last is None:
        return True
    interval = 86400 / max(
        1, runs_per_day(str((cronjob.get("spec") or {}).get("schedule", "")))
    )
    return (scheduled - last).total_seconds() > LOST_RUN_INTERVALS * interval


def eviction_keeps_the_run(job: Mapping[str, Any]) -> bool:
    """Return whether the Job makes a new Pod after an eviction instead of failing.

    A Pod failure policy that ignores ``DisruptionTarget`` does not count the eviction. Without
    one, the eviction counts as a failed try, so the Job needs a try left.
    """
    spec = job.get("spec") or {}
    for rule in (spec.get("podFailurePolicy") or {}).get("rules") or []:
        conditions = rule.get("onPodConditions") or []
        if rule.get("action") == "Ignore" and any(
            condition.get("type") == "DisruptionTarget"
            and str(condition.get("status", "True")) == "True"
            for condition in conditions
        ):
            return True
    backoff_limit = spec.get("backoffLimit", 6)
    failed = (job.get("status") or {}).get("failed", 0)
    return isinstance(backoff_limit, int) and int(failed or 0) < backoff_limit


def decide(pod: Mapping[str, Any], stall: Stall, owners: Owners) -> Decision:
    """Return the outcome and action for one stalled Pod, before the run-wide limits."""
    label = str(((pod.get("metadata") or {}).get("labels") or {}).get(OUTCOME_LABEL, ""))
    owner = (
        f"Job/{_name(owners.job)}"
        if owners.job
        else (f"ReplicaSet/{_name(owners.replicaset)}" if owners.replicaset else "")
    )
    if owners.cronjob:
        workload = f"CronJob/{_name(owners.cronjob)}"
        runs = runs_per_day(str((owners.cronjob.get("spec") or {}).get("schedule", "")))
        outcome = "end-run" if runs >= FREQUENT_RUNS_PER_DAY else "replace"
        reason = f"CronJob with {runs} runs a day"
    elif owners.replicaset and owners.deployment:
        workload = f"Deployment/{owners.deployment}"
        outcome, reason = "replace", "Pod of a Deployment"
    else:
        workload = ""
        outcome, reason = "report", "no CronJob or Deployment controls the Pod"
    if label in OUTCOMES:
        outcome, reason = label, f"label {OUTCOME_LABEL}={label}"
    if outcome == "end-run" and not (owners.job and owners.cronjob):
        outcome, reason = "report", f"{reason}, but no Job of a CronJob to end"
    if outcome == "replace" and not (owners.job or owners.replicaset):
        outcome, reason = "report", f"{reason}, but no Job or ReplicaSet to replace the Pod"
    if outcome == "replace":
        holder = owners.job or owners.replicaset or {}
        count = int(
            ((holder.get("metadata") or {}).get("annotations") or {}).get(
                REPLACEMENTS_ANNOTATION, "0"
            )
            or 0
        )
        if count >= MAX_REPLACEMENTS:
            outcome, reason = "report", f"{owner} already had {count} replacements"
        elif owners.job and not eviction_keeps_the_run(owners.job):
            outcome, reason = "report", f"{reason}, but an eviction would fail {owner}"
    if outcome == "end-run" and owners.job and owners.cronjob:
        lost = previous_run_lost(owners.job, owners.cronjob)
        action = "fail-job" if lost else "delete-job"
        reason += "; the run before did not succeed either" if lost else "; the first lost run"
    else:
        action = {"replace": "evict", "report": "none"}.get(outcome, "none")
    return Decision(stall, outcome, action, reason, owner, workload)


def limit(decisions: Sequence[Decision]) -> list[Decision]:
    """Apply the run-wide limits: a wide stall changes nothing, and at most ``MAX_ACTIONS``."""
    acting = [decision for decision in decisions if decision.action != "none"]
    nodes = {decision.stall.node for decision in acting if decision.stall.node}
    if len(nodes) >= WIDE_NODES:
        return [
            replace(
                decision,
                outcome="report",
                action="none",
                reason=f"{decision.reason}; stalls on {len(nodes)} nodes at once",
            )
            if decision.action != "none"
            else decision
            for decision in decisions
        ]
    limited: list[Decision] = []
    actions = 0
    for decision in decisions:
        if decision.action != "none":
            actions += 1
            if actions > MAX_ACTIONS:
                decision = replace(
                    decision,
                    outcome="report",
                    action="none",
                    reason=f"{decision.reason}; over {MAX_ACTIONS} changes",
                )
        limited.append(decision)
    return limited


def act(client: _Client, decision: Decision, owners: Owners) -> Decision:
    """Make the change of one decision and return it with its result."""
    namespace, pod = decision.stall.namespace, decision.stall.pod
    try:
        if decision.action == "delete-job":
            client.request(
                f"/apis/batch/v1/namespaces/{namespace}/jobs/{_name(owners.job)}",
                method="DELETE",
                query={"propagationPolicy": "Background"},
            )
        elif decision.action == "fail-job":
            client.request(
                f"/apis/batch/v1/namespaces/{namespace}/jobs/{_name(owners.job)}",
                method="PATCH",
                payload={"spec": {"activeDeadlineSeconds": 1}},
                content_type=MERGE_PATCH,
            )
        elif decision.action == "evict":
            holder = owners.job or owners.replicaset or {}
            count = int(
                ((holder.get("metadata") or {}).get("annotations") or {}).get(
                    REPLACEMENTS_ANNOTATION, "0"
                )
                or 0
            )
            base = "/apis/batch/v1" if owners.job else "/apis/apps/v1"
            kind = "jobs" if owners.job else "replicasets"
            client.request(
                f"{base}/namespaces/{namespace}/{kind}/{_name(holder)}",
                method="PATCH",
                payload={
                    "metadata": {"annotations": {REPLACEMENTS_ANNOTATION: str(count + 1)}}
                },
                content_type=MERGE_PATCH,
            )
            client.request(
                f"/api/v1/namespaces/{namespace}/pods/{pod}/eviction",
                method="POST",
                payload={
                    "apiVersion": "policy/v1",
                    "kind": "Eviction",
                    "metadata": {"name": pod, "namespace": namespace},
                },
            )
        else:
            return decision
    except Exception as error:  # noqa: BLE001 - one failed change must not stop the others.
        return replace(decision, error=str(error))
    return replace(decision, done=True)


def _paged(client: _Client, path: str, query: Mapping[str, str]) -> Iterator[dict[str, Any]]:
    """Read every item of a listing in pages of 200, with a field selector."""
    page_query = {**query, "limit": "200"}
    while True:
        page = client.request(path, query=page_query)
        yield from page.get("items") or []
        token = (page.get("metadata") or {}).get("continue")
        if not token:
            return
        page_query = {**query, "limit": "200", "continue": token}


def _pod_events(
    events: Iterable[Mapping[str, Any]], pods: Sequence[Mapping[str, Any]]
) -> dict[str | None, list[Mapping[str, Any]]]:
    """Keep events of pending Pods by name in page order. The caller checks each UID."""
    pending = {(pod.get("metadata") or {}).get("name") for pod in pods}
    grouped: dict[str | None, list[Mapping[str, Any]]] = {}
    for event in events:
        name = (event.get("involvedObject") or {}).get("name")
        if name in pending:
            grouped.setdefault(name, []).append(event)
    return grouped


def save_evidence(
    store: BundleStore,
    settings: FailureLogUploadSettings,
    pod: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    decision: Decision,
    now: datetime,
) -> str:
    """Upload the Pod, its events, and the decision, and return the bundle prefix."""
    stall = decision.stall
    prefix = "/".join(
        (
            settings.prefix.strip("/"),
            "pull-stall",
            stall.namespace,
            stall.pod,
            now.strftime("%Y%m%dT%H%M%SZ"),
        )
    )
    with tempfile.TemporaryDirectory(prefix="pull-stall-") as directory:
        folder = Path(directory)
        (folder / "pod.json").write_text(json.dumps(pod, indent=2, sort_keys=True) + "\n")
        (folder / "events.json").write_text(
            json.dumps(list(events), indent=2, sort_keys=True) + "\n"
        )
        (folder / "decision.json").write_text(json.dumps(asdict(decision), indent=2) + "\n")
        publish_bundle(store, folder, prefix, bundle_receipt(settings.bucket, prefix))
    return prefix


def recover(
    client: _Client,
    namespaces: Sequence[str],
    sizes: Mapping[str, int],
    now: datetime,
    *,
    evidence: Callable[[Mapping[str, Any], Sequence[Mapping[str, Any]], Decision], str] | None,
    dry_run: bool = False,
) -> tuple[list[Decision], int]:
    """Find the stalled Pods of each namespace, decide, save evidence, and act.

    Returns:
        The decisions, and the count of errors: failed listings, evidence, or changes.
    """
    errors = 0
    found: list[tuple[dict[str, Any], list[Mapping[str, Any]], Decision, Owners]] = []
    cache: dict[str, Any] = {}
    for namespace in namespaces:
        try:
            pods = list(
                _paged(
                    client,
                    f"/api/v1/namespaces/{namespace}/pods",
                    {"fieldSelector": "status.phase=Pending"},
                )
            )
            if not pods:
                continue
            events = _pod_events(
                _paged(
                    client,
                    f"/api/v1/namespaces/{namespace}/events",
                    {"fieldSelector": "involvedObject.kind=Pod"},
                ),
                pods,
            )
        except Exception as error:  # noqa: BLE001 - one namespace must not hide the others.
            errors += 1
            print(
                f"Could not list Pods or events in {namespace}: {error}",
                file=sys.stderr,
                flush=True,
            )
            continue
        for pod in pods:
            metadata = pod.get("metadata") or {}
            valid_uids = {None, "", metadata.get("uid")}
            pod_events = [
                event
                for event in events.get(metadata.get("name"), [])
                if (event.get("involvedObject") or {}).get("uid") in valid_uids
            ]
            stalls = find_stalls(pod, pod_events, sizes, now)
            if not stalls:
                continue
            owners = read_owners(client, namespace, pod, cache)
            found.append((pod, pod_events, decide(pod, stalls[0], owners), owners))
    decisions = limit([decision for _, _, decision, _ in found])
    results: list[Decision] = []
    for (pod, pod_events, _, owners), decision in zip(found, decisions, strict=True):
        if evidence is not None:
            try:
                evidence(pod, pod_events, decision)
            except Exception as error:  # noqa: BLE001 - no change without evidence.
                errors += 1
                print(
                    f"Could not save evidence of {decision.stall.pod}: {error}",
                    file=sys.stderr,
                    flush=True,
                )
                results.append(
                    replace(decision, action="none", reason=f"{decision.reason}; no evidence")
                )
                continue
        result = decision if dry_run else act(client, decision, owners)
        errors += 1 if result.error else 0
        results.append(result)
    return results, errors


def _evidence_writer(
    now: datetime,
) -> Callable[[Mapping[str, Any], Sequence[Mapping[str, Any]], Decision], str]:
    """Return the evidence writer of a run, with the failure-log bucket of its environment."""
    settings = FailureLogUploadSettings.from_environment()
    settings.require_credentials()
    store = S3Uploader(
        endpoint_url=settings.endpoint_url,
        bucket=settings.bucket,
        access_key_id=settings.access_key_id,
        secret_access_key=settings.secret_access_key,
        region=settings.region,
    )

    def write(
        pod: Mapping[str, Any], events: Sequence[Mapping[str, Any]], decision: Decision
    ) -> str:
        return save_evidence(store, settings, pod, events, decision, now)

    return write


def main(argv: list[str] | None = None) -> int:
    """Run one recovery pass and exit 1 when a listing, an upload, or a change failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--namespace", action="append", dest="namespaces", required=True)
    parser.add_argument(
        "--dry-run", action="store_true", help="Decide and print; change nothing."
    )
    args = parser.parse_args(argv)
    client = KubernetesServiceAccountClient.from_environment()
    now = datetime.now(timezone.utc)
    evidence = None if args.dry_run else _evidence_writer(now)
    decisions, errors = recover(
        client, args.namespaces, load_sizes(), now, evidence=evidence, dry_run=args.dry_run
    )
    for decision in decisions:
        print(json.dumps(asdict(decision), sort_keys=True), flush=True)
    print(f"{len(decisions)} stalled Pods, {errors} errors.", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
