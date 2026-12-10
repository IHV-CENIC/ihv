#!/usr/bin/env bash
# Purpose: Sample the cgroup memory behind Prometheus memory alerts for named Pods.
# Usage: k8s/diagnostics/prometheus_memory_audit.sh NAMESPACE POD [POD...]
# Environment: SAMPLE_COUNT (default 4) sets the number of rounds. SAMPLE_INTERVAL_SECONDS
#   (default 15) sets the wait between rounds.
# Output: One tab-separated header, then one row for each Pod in each round. The working set is
#   memory.current minus inactive_file, as cAdvisor reports it.
# Notes: Read-only. The script reads the default container of each Pod. That container must
#   have a memory limit, sh, cat, sed, and a cgroup v2 file system.
set -euo pipefail

if (($# < 2)); then
  echo "Usage: $0 NAMESPACE POD [POD...]" >&2
  exit 2
fi
namespace=$1
shift
pods=("$@")
sample_count=${SAMPLE_COUNT:-4}
sample_interval_seconds=${SAMPLE_INTERVAL_SECONDS:-15}

printf 'observed_at\tpod\tmemory_current_bytes\tmemory_max_bytes\tinactive_file_bytes\tworking_set_bytes\tworking_set_basis_points\tmax_events\toom_events\toom_kill_events\n'
for ((sample = 1; sample <= sample_count; sample++)); do
  observed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  for pod_name in "${pods[@]}"; do
    values=$(kubectl -n "$namespace" exec "$pod_name" -- sh -c '
      memory_current=$(cat /sys/fs/cgroup/memory.current)
      memory_max=$(cat /sys/fs/cgroup/memory.max)
      inactive_file=$(sed -n "s/^inactive_file //p" /sys/fs/cgroup/memory.stat)
      working_set=$((memory_current - inactive_file))
      working_set_basis_points=$((working_set * 10000 / memory_max))
      max_events=$(sed -n "s/^max //p" /sys/fs/cgroup/memory.events)
      oom_events=$(sed -n "s/^oom //p" /sys/fs/cgroup/memory.events)
      oom_kill_events=$(sed -n "s/^oom_kill //p" /sys/fs/cgroup/memory.events)
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s" \
        "$memory_current" \
        "$memory_max" \
        "$inactive_file" \
        "$working_set" \
        "$working_set_basis_points" \
        "$max_events" \
        "$oom_events" \
        "$oom_kill_events"
    ')
    printf '%s\t%s\t%s\n' "$observed_at" "$pod_name" "$values"
  done
  if ((sample < sample_count)); then
    sleep "$sample_interval_seconds"
  fi
done
