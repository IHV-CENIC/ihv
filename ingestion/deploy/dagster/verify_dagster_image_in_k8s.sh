#!/usr/bin/env bash
set -euo pipefail

# Verify the published Dagster image without build-context files or mounted source code.
# Usage: verify_dagster_image_in_k8s.sh <image@sha256:digest>
# K8S_NAMESPACE selects the namespace. The isolated Job imports the guarded sorting runtime.

image="${1:?Supply an immutable Dagster image digest}"
if [[ ! "${image}" =~ @sha256:[0-9a-f]{64}$ ]]; then
    echo "Expected an immutable Dagster image digest." >&2
    exit 2
fi
namespace="${K8S_NAMESPACE:-ihv-cenic}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
manifest="$(mktemp)"
trap 'rm -f "${manifest}"' EXIT
# constrain adds the dagster-runs host list of the node registry, so the check avoids the
# nodes that our Dagster runs avoid.
python3 - "${image}" "${namespace}" <<'PY' |
import json
import sys

image, namespace = sys.argv[1:]
print(json.dumps({
    "apiVersion": "batch/v1", "kind": "Job",
    "metadata": {"generateName": "verify-map-dagster-", "namespace": namespace},
    "spec": {
        "backoffLimit": 0, "activeDeadlineSeconds": 600,
        "ttlSecondsAfterFinished": 604800,
        "template": {"spec": {
            "restartPolicy": "Never", "automountServiceAccountToken": False,
            "containers": [{
                "name": "verify", "image": image,
                "command": ["python", "-c", (
                    "from ingestion.review.actions.copy_requests import run_copy_tagging_request; "
                    "from common.s3.copy_receipt import listed_identity; "
                    "assert callable(run_copy_tagging_request) and callable(listed_identity); "
                    "print('Published-image sorting imports verified')"
                )],
                "resources": {"requests": {"cpu": "1", "memory": "2Gi"},
                              "limits": {"cpu": "1", "memory": "2Gi"}},
            }],
        }},
    },
}))
PY
    (cd "${root}" && python3 -m k8s.nodes.cluster_node_exclusions constrain --profiles dagster-runs) \
        >"${manifest}"
job="$(kubectl -n "${namespace}" create -f "${manifest}" -o jsonpath='{.metadata.name}')"
if ! python3 - "${namespace}" "${job}" <<'PYWAIT'
import json
import subprocess
import sys
import time

namespace, job = sys.argv[1:]
for _ in range(124):
    payload = json.loads(subprocess.check_output([
        "kubectl", "-n", namespace, "get", "job", job, "-o", "json",
    ]))
    conditions = {row["type"] for row in payload.get("status", {}).get("conditions", [])
                  if row.get("status") == "True"}
    if conditions & {"Failed", "FailureTarget"}:
        raise SystemExit(1)
    if "Complete" in conditions:
        raise SystemExit(0)
    time.sleep(5)
raise SystemExit("Published image verification timed out")
PYWAIT
then
    kubectl -n "${namespace}" logs "job/${job}" >&2 || true
    exit 1
fi
kubectl -n "${namespace}" logs "job/${job}" >&2
if [[ "$(kubectl -n "${namespace}" get job "${job}" -o jsonpath='{.status.succeeded}')" != "1" ]]; then
    echo "Published Dagster image verification failed: ${job}" >&2
    exit 1
fi
echo "export MAP_DAGSTER_VERIFY_JOB=${job}"
