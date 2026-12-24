#!/usr/bin/env bash
# Purpose: Apply a manifest with one CronJob and keep the suspended state of the live CronJob.
# Usage: k8s/jobs/apply_keeping_suspend.sh <manifest> <namespace> <cronjob> [--enable]
# Behavior: The manifest records the state that we intend to run. An existing CronJob keeps its
#   live suspend value, so a routine apply cannot stop a running schedule or start a held one.
#   A new CronJob starts suspended until its qualification passes, and --enable applies it
#   running. A failed lookup stops the script before the apply. The script reads the manifest
#   at HEAD of the repository that holds it, so the uncommitted edit of another session stays
#   out. It warns when the working file differs.
# Side effects: kubectl apply of the committed manifest.
# Exit behavior: 2 for invalid arguments, an uncommitted manifest, or a manifest without
#   exactly one suspend line.
set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 || ($# -eq 4 && "$4" != --enable) ]]; then
	echo "Usage: $0 <manifest> <namespace> <cronjob> [--enable]" >&2
	exit 2
fi
manifest=$1
namespace=$2
cronjob=$3
reader="$(cd "$(dirname "${BASH_SOURCE[0]}")/../dev" && pwd)/apply_committed.py"

text=$(python3 "$reader" show "$manifest") || exit 2
count=$(grep -cE '^  suspend: (true|false)$' <<<"$text" || true)
if [[ "$count" != 1 ]]; then
	echo "Expected one CronJob suspend line in ${manifest}, found ${count}" >&2
	exit 2
fi

if [[ "${4:-}" == --enable ]]; then
	suspended=false
else
	# The lookup prints nothing for an absent CronJob, and name/suspend for an existing one.
	live=$(kubectl -n "$namespace" get cronjob "$cronjob" --ignore-not-found \
		-o 'jsonpath={.metadata.name}/{.spec.suspend}')
	if [[ -z "$live" ]]; then
		suspended=true
	else
		# The API server defaults an unset suspend to false.
		suspended=${live#*/}
		suspended=${suspended:-false}
	fi
fi
echo "Applying ${namespace}/${cronjob} with suspend: ${suspended}" >&2
sed -E "s/^  suspend: (true|false)\$/  suspend: ${suspended}/" <<<"$text" |
	kubectl apply -f -
