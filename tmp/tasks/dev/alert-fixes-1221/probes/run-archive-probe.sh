#!/bin/sh
# Usage: run-archive-probe.sh LABEL RUNTIME_IMAGE
# Runs one sweep of the failed-Job archive from the CronJob's Job template with the new runtime
# image. The Job has no owner, so its result does not count for the CronJob. The archive sends
# no message. Saves the Job, the Pod, and the log.
set -eu
label="$1"
image="$2"
dir="$(cd "$(dirname "$0")" && pwd)"
name="archive-probe-${label}-$(date -u +%H%M)"
echo "${name}" > "${dir}/archive-${label}-name.txt"
kubectl -n ihv-cenic create job "${name}" --from=cronjob/ihv-failed-job-archive --dry-run=client -o json \
  | jq --arg image "${image}" '
      del(.metadata.ownerReferences)
      | .metadata.labels["app.kubernetes.io/component"] = "probe"
      | .spec.template.spec.containers[0].image = $image' > "${dir}/archive-${label}.json"
kubectl -n ihv-cenic apply -f "${dir}/archive-${label}.json"
kubectl -n ihv-cenic wait --for=condition=Complete "job/${name}" --timeout=900s \
  || kubectl -n ihv-cenic wait --for=condition=Failed "job/${name}" --timeout=5s || true
kubectl -n ihv-cenic logs "job/${name}" --timestamps > "${dir}/archive-${label}-log.txt" 2>&1 || true
kubectl -n ihv-cenic get job "${name}" -o yaml > "${dir}/archive-${label}-job-final.yaml"
kubectl -n ihv-cenic get pods -l "job-name=${name}" -o yaml > "${dir}/archive-${label}-pod-final.yaml"
echo "done ${name}"
