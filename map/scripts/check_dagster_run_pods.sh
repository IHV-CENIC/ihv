#!/usr/bin/env bash
set -euo pipefail

# Check Dagster run-launcher pods for scheduling and image-pull failures.
#
# The script intentionally exits nonzero when it finds stuck run pods so the shared
# failure-logging wrapper can persist diagnostics and send the configured alert.

namespace="${POD_NAMESPACE:-${K8S_NAMESPACE:-ihv-cenic}}"
selector="${MAP_DAGSTER_RUN_POD_SELECTOR:-app=map-dagster-run}"
field_selector="${MAP_DAGSTER_RUN_POD_FIELD_SELECTOR:-status.phase!=Succeeded,status.phase!=Failed}"
max_pending_seconds="${MAP_DAGSTER_RUN_POD_MAX_PENDING_SECONDS:-900}"
kubectl_request_timeout="${MAP_DAGSTER_RUN_POD_KUBECTL_REQUEST_TIMEOUT:-30s}"
kubectl_attempts="${MAP_DAGSTER_RUN_POD_KUBECTL_ATTEMPTS:-3}"
kubectl_retry_delay_seconds="${MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS:-2}"
projected_token_max_age_seconds="${MAP_DAGSTER_RUN_POD_TOKEN_MAX_AGE_SECONDS:-300}"
now_epoch="${MAP_DAGSTER_RUN_POD_HEALTH_NOW_EPOCH:-}"
python_bin="${PYTHON:-python3}"
check_timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

tmp_json="$(mktemp "${TMPDIR:-/tmp}/dagster-run-pods.XXXXXX.json")"
tmp_events_json="$(mktemp "${TMPDIR:-/tmp}/dagster-run-events.XXXXXX.json")"
kubectl_stderr="$(mktemp "${TMPDIR:-/tmp}/dagster-run-pods.XXXXXX.stderr")"
trap 'rm -f "${tmp_json}" "${tmp_events_json}" "${kubectl_stderr}"' EXIT

projected_token_state() {
    "${python_bin}" - "${token_path}" "${projected_token_max_age_seconds}" "${now_epoch}" <<'PY'
from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path


token_path = Path(sys.argv[1])
max_age_seconds = int(sys.argv[2])
now_epoch = int(sys.argv[3]) if sys.argv[3] else int(time.time())
token = token_path.read_text(encoding="utf-8").strip()

try:
    payload_segment = token.split(".")[1]
    payload_segment += "=" * (-len(payload_segment) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload_segment))
    issued_at = int(claims["iat"])
    expires_at = int(claims["exp"])
except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError):
    print("opaque")
else:
    if expires_at <= now_epoch:
        print("expired")
    elif now_epoch - issued_at > max_age_seconds:
        print("too-old")
    else:
        print("current")
PY
}

configure_kubectl_incluster() {
    if [[ -z "${KUBERNETES_SERVICE_HOST:-}" ]]; then
        return 0
    fi

    service_account_dir="${KUBERNETES_SERVICEACCOUNT_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
    token_path="${service_account_dir}/token"
    ca_path="${service_account_dir}/ca.crt"
    namespace_path="${service_account_dir}/namespace"
    if [[ ! -r "${token_path}" || ! -r "${ca_path}" ]]; then
        echo "Dagster run pod health check at ${check_timestamp}: service account token or CA is not readable under ${service_account_dir}" >&2
        return 1
    fi

    token_state="$(projected_token_state)"
    if [[ "${token_state}" == "expired" || "${token_state}" == "too-old" ]]; then
        echo "Dagster run pod health check at ${check_timestamp}: skipping stale projected service account token (${token_state}); the pod started too late for a trustworthy API check" >&2
        return 75
    fi

    kube_host="${KUBERNETES_SERVICE_HOST:-kubernetes.default.svc}"
    kube_port="${KUBERNETES_SERVICE_PORT_HTTPS:-${KUBERNETES_SERVICE_PORT:-443}}"
    kube_namespace="${namespace}"
    if [[ -r "${namespace_path}" ]]; then
        kube_namespace="$(cat "${namespace_path}")"
    fi

    kubeconfig_dir="${TMPDIR:-/tmp}/map-dagster-kubeconfig"
    mkdir -p "${kubeconfig_dir}"
    export KUBECONFIG="${kubeconfig_dir}/config"

    kubectl config set-cluster map-dagster-incluster \
        --server="https://${kube_host}:${kube_port}" \
        --certificate-authority="${ca_path}" \
        --embed-certs=true >/dev/null
    kubectl config set-credentials map-dagster-incluster \
        --token="$(cat "${token_path}")" >/dev/null
    kubectl config set-context map-dagster-incluster \
        --cluster=map-dagster-incluster \
        --user=map-dagster-incluster \
        --namespace="${kube_namespace}" >/dev/null
    kubectl config use-context map-dagster-incluster >/dev/null
}

if ! [[ "${projected_token_max_age_seconds}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_TOKEN_MAX_AGE_SECONDS must be a positive integer: ${projected_token_max_age_seconds}" >&2
    exit 2
fi

if configure_kubectl_incluster; then
    :
else
    configure_status=$?
    if ((configure_status == 75)); then
        exit 0
    fi
    exit 1
fi

if ! [[ "${kubectl_attempts}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_KUBECTL_ATTEMPTS must be a positive integer: ${kubectl_attempts}" >&2
    exit 2
fi
if ! [[ "${kubectl_retry_delay_seconds}" =~ ^[0-9]+$ ]]; then
    echo "MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS must be a non-negative integer: ${kubectl_retry_delay_seconds}" >&2
    exit 2
fi

kubectl_args=(--request-timeout="${kubectl_request_timeout}" -n "${namespace}" get pods -l "${selector}" -o json)
if [[ -n "${field_selector}" ]]; then
    kubectl_args+=(--field-selector "${field_selector}")
fi

status=1
for ((attempt = 1; attempt <= kubectl_attempts; attempt += 1)); do
    if kubectl "${kubectl_args[@]}" >"${tmp_json}" 2>"${kubectl_stderr}"; then
        status=0
        break
    else
        status=$?
    fi
    if ((attempt < kubectl_attempts)); then
        echo "Dagster run pod health check at ${check_timestamp}: kubectl list attempt ${attempt}/${kubectl_attempts} failed; retrying" >&2
        sleep "${kubectl_retry_delay_seconds}"
    fi
done
if ((status != 0)); then
    echo "Dagster run pod health check failed at ${check_timestamp}: kubectl could not list pods in namespace ${namespace}" >&2
    cat "${kubectl_stderr}" >&2
    exit "${status}"
fi

if ! kubectl \
    --request-timeout="${kubectl_request_timeout}" \
    -n "${namespace}" \
    get events \
    --field-selector type=Warning \
    -o json >"${tmp_events_json}" 2>"${kubectl_stderr}"; then
    echo "Dagster run pod health check at ${check_timestamp}: warning events are unavailable; continuing with pod status only" >&2
    cat "${kubectl_stderr}" >&2
    printf '{"items":[]}\n' >"${tmp_events_json}"
fi

"${python_bin}" - "${tmp_json}" "${tmp_events_json}" "${max_pending_seconds}" "${now_epoch}" "${check_timestamp}" <<'PY'
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


BAD_WAITING_REASONS = {
    "CreateContainerConfigError",
    "CreateContainerError",
    "CrashLoopBackOff",
    "ErrImagePull",
    "ImagePullBackOff",
    "InvalidImageName",
    "RunContainerError",
}


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse a Kubernetes RFC3339 timestamp."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def pod_age_seconds(pod: Mapping[str, Any], now: datetime) -> int:
    """Return pod age in seconds, or zero when the timestamp is unavailable."""
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    created = parse_timestamp(str(metadata.get("creationTimestamp") or ""))
    if created is None:
        return 0
    return max(0, int((now - created).total_seconds()))


def pod_name(pod: Mapping[str, Any]) -> str:
    """Return the Kubernetes pod name for diagnostic output."""
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    return str(metadata.get("name") or "unknown")


def event_timestamp(event: Mapping[str, Any]) -> str:
    """Return one sortable Kubernetes event timestamp."""
    series = event.get("series") if isinstance(event.get("series"), Mapping) else {}
    metadata = (
        event.get("metadata") if isinstance(event.get("metadata"), Mapping) else {}
    )
    for value in (
        series.get("lastObservedTime"),
        event.get("eventTime"),
        event.get("lastTimestamp"),
        metadata.get("creationTimestamp"),
    ):
        if value:
            return str(value)
    return ""


def latest_warning_event(
    pod: Mapping[str, Any],
    events: list[Mapping[str, Any]],
) -> tuple[str, str] | None:
    """Return the newest Warning event associated with one pod."""
    metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
    name = str(metadata.get("name") or "")
    uid = str(metadata.get("uid") or "")
    matches: list[Mapping[str, Any]] = []
    for event in events:
        involved = (
            event.get("involvedObject")
            if isinstance(event.get("involvedObject"), Mapping)
            else {}
        )
        if involved.get("kind") != "Pod" or str(involved.get("name") or "") != name:
            continue
        event_uid = str(involved.get("uid") or "")
        if uid and event_uid and uid != event_uid:
            continue
        matches.append(event)
    if not matches:
        return None
    latest = max(matches, key=event_timestamp)
    reason = str(latest.get("reason") or "Warning")
    message = str(latest.get("message") or "").strip()
    return reason, message


TRANSIENT_IMAGE_PULL_REASONS = {"ErrImagePull", "ImagePullBackOff"}


def waiting_status_problems(
    pod: Mapping[str, Any],
    *,
    now: datetime,
    max_pending_seconds: int,
) -> list[str]:
    """Return container waiting-state health problems for one pod."""
    status = pod.get("status") if isinstance(pod.get("status"), Mapping) else {}
    problems: list[str] = []
    statuses = []
    for key in ("initContainerStatuses", "containerStatuses"):
        value = status.get(key)
        if isinstance(value, list):
            statuses.extend(item for item in value if isinstance(item, Mapping))
    for container in statuses:
        state = container.get("state") if isinstance(container.get("state"), Mapping) else {}
        waiting = state.get("waiting") if isinstance(state.get("waiting"), Mapping) else None
        if not waiting:
            continue
        reason = str(waiting.get("reason") or "")
        if reason not in BAD_WAITING_REASONS:
            continue
        if (
            reason in TRANSIENT_IMAGE_PULL_REASONS
            and pod_age_seconds(pod, now) < max_pending_seconds
        ):
            continue
        message = str(waiting.get("message") or "").strip()
        image = str(container.get("image") or "").strip()
        detail = f"pod/{pod_name(pod)} container={container.get('name', 'unknown')}"
        detail = f"{detail} waiting={reason}"
        if image:
            detail = f"{detail} image={image}"
        if message:
            detail = f"{detail} message={message}"
        problems.append(detail)
    return problems


def unscheduled_condition(status: Mapping[str, Any]) -> tuple[str, str] | None:
    """Return the unscheduled condition reason/message when Kubernetes reports one."""
    conditions = status.get("conditions")
    if not isinstance(conditions, list):
        return None
    for condition in conditions:
        if not isinstance(condition, Mapping):
            continue
        if condition.get("type") != "PodScheduled" or condition.get("status") != "False":
            continue
        reason = str(condition.get("reason") or "PodScheduled=False")
        message = str(condition.get("message") or "").strip()
        return reason, message
    return None


def pending_status_problem(
    pod: Mapping[str, Any],
    *,
    events: list[Mapping[str, Any]],
    now: datetime,
    max_pending_seconds: int,
) -> str | None:
    """Return a pending/unknown pod health problem when it exceeds the threshold."""
    status = pod.get("status") if isinstance(pod.get("status"), Mapping) else {}
    phase = str(status.get("phase") or "")
    if phase == "Unknown":
        return f"pod/{pod_name(pod)} phase=Unknown"
    if phase != "Pending":
        return None
    age_seconds = pod_age_seconds(pod, now)
    if age_seconds < max_pending_seconds:
        return None
    condition = unscheduled_condition(status)
    if condition is None:
        event = latest_warning_event(pod, events)
        if event is None:
            reason, message = "Pending", ""
        else:
            reason, message = event
    else:
        reason, message = condition
    detail = f"pod/{pod_name(pod)} phase=Pending age_seconds={age_seconds} reason={reason}"
    if message:
        detail = f"{detail} message={message}"
    return detail


def health_problems(
    pods: list[Mapping[str, Any]],
    *,
    events: list[Mapping[str, Any]],
    now: datetime,
    max_pending_seconds: int,
) -> list[str]:
    """Return all run pod health problems that should fail the probe."""
    problems: list[str] = []
    for pod in pods:
        metadata = pod.get("metadata") if isinstance(pod.get("metadata"), Mapping) else {}
        if metadata.get("deletionTimestamp"):
            continue
        problems.extend(
            waiting_status_problems(
                pod,
                now=now,
                max_pending_seconds=max_pending_seconds,
            )
        )
        pending_problem = pending_status_problem(
            pod,
            events=events,
            now=now,
            max_pending_seconds=max_pending_seconds,
        )
        if pending_problem:
            problems.append(pending_problem)
    return problems


payload_path = Path(sys.argv[1])
events_path = Path(sys.argv[2])
max_pending_seconds = int(sys.argv[3])
raw_now_epoch = sys.argv[4]
check_timestamp = sys.argv[5]
if raw_now_epoch:
    now = datetime.fromtimestamp(int(raw_now_epoch), tz=timezone.utc)
else:
    now = datetime.now(timezone.utc)
if not check_timestamp:
    check_timestamp = now.isoformat().replace("+00:00", "Z")

payload = json.loads(payload_path.read_text(encoding="utf-8"))
items = payload.get("items") if isinstance(payload, Mapping) else []
pods = [item for item in items if isinstance(item, Mapping)]
events_payload = json.loads(events_path.read_text(encoding="utf-8"))
event_items = (
    events_payload.get("items") if isinstance(events_payload, Mapping) else []
)
events = [item for item in event_items if isinstance(item, Mapping)]
problems = health_problems(
    pods,
    events=events,
    now=now,
    max_pending_seconds=max_pending_seconds,
)

if problems:
    print(
        f"Dagster run pod health check found {len(problems)} issue(s) at {check_timestamp}:",
        file=sys.stderr,
    )
    for problem in problems:
        print(f"- {problem}", file=sys.stderr)
    sys.exit(1)

print(
    f"Checked {len(pods)} Dagster run pod(s) at {check_timestamp}; "
    "no launcher pod health issues found."
)
PY
