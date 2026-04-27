#!/usr/bin/env bash
# Trigger an ad-hoc run of the ihv-s3-to-cephfs-nightly CronJob.
# Usage: storage/scripts/trigger_s3_to_cephfs_now.sh [<suffix>]
set -euo pipefail

CRONJOB="ihv-s3-to-cephfs-nightly"
NAMESPACE="ihv-cenic"
SUFFIX="${1:-$(date +%Y%m%d-%H%M%S)}"
JOB_NAME="${CRONJOB}-manual-${SUFFIX}"

kubectl \
  --namespace "${NAMESPACE}" \
  create job \
  --from="cronjob/${CRONJOB}" \
  "${JOB_NAME}"

echo "Job '${JOB_NAME}' created in namespace '${NAMESPACE}'."
echo "Follow logs: kubectl -n ${NAMESPACE} logs -f job/${JOB_NAME} -c sync"
