#!/usr/bin/env sh
set -eu

# Trigger an ad hoc run using the CronJob template.
# This preserves a single execution path and keeps lock/deadline behavior identical.

NAMESPACE="${1:-ihv-cenic}"
CRONJOB_NAME="${2:-ihv-nextcloud-mirror-nightly}"
STAMP="$(date -u +%Y%m%d%H%M%S)"
JOB_NAME="ihv-nextcloud-mirror-manual-${STAMP}"

kubectl -n "${NAMESPACE}" create job --from=cronjob/${CRONJOB_NAME} "${JOB_NAME}"
echo "Created Job ${JOB_NAME} from CronJob ${CRONJOB_NAME} in namespace ${NAMESPACE}"
