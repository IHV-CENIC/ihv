#!/usr/bin/env bash
# Trigger an ad hoc run of the `ihv-s3-to-cephfs-nightly` CronJob.
#
# Usage:
#   storage/scripts/trigger_s3_to_cephfs_now.sh [<suffix>]
#
# This is the operator-facing manual trigger for the normal S3 -> CephFS ingestion workflow. It
# clones the CronJob into one uniquely named Job so operators can force a sync immediately
# without waiting for the next schedule tick and without colliding with earlier manual runs.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../k8s/jobs/cronjob_manual_trigger_common.sh
source "${HERE}/../../k8s/jobs/cronjob_manual_trigger_common.sh"

CRONJOB="ihv-s3-to-cephfs-nightly"
NAMESPACE="ihv-cenic"
SUFFIX="${1:-$(date +%Y%m%d-%H%M%S)}"
# Keep the manual-run suffix configurable so operators can choose a memorable label when they
# need to correlate one forced sync with logs or follow-up troubleshooting.
JOB_NAME="$(manual_cronjob_job_name "${CRONJOB}" "${SUFFIX}")"

create_manual_cronjob_job "${NAMESPACE}" "${CRONJOB}" "${JOB_NAME}"

echo "Job '${JOB_NAME}' created in namespace '${NAMESPACE}'."
echo "Follow logs: kubectl -n ${NAMESPACE} logs -f job/${JOB_NAME} -c sync"
