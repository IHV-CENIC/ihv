#!/usr/bin/env bash
set -euo pipefail

# Shared helpers for manual CronJob-triggered Jobs.

# manual_cronjob_job_name returns the bounded Job name used for one manual CronJob clone.
# Args:
#   $1: CronJob name
#   $2: manual-run suffix
manual_cronjob_job_name() {
	local cronjob_name="$1"
	local run_suffix="$2"
	printf '%s\n' "${cronjob_name}-manual-${run_suffix}"
}

# create_manual_cronjob_job clones one CronJob into a manual Job in the requested namespace.
# Args:
#   $1: namespace
#   $2: CronJob name
#   $3: Job name
create_manual_cronjob_job() {
	local namespace="$1"
	local cronjob_name="$2"
	local job_name="$3"
	kubectl -n "${namespace}" create job --from="cronjob/${cronjob_name}" "${job_name}"
}