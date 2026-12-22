#!/usr/bin/env bash
# Wait for each retention qualification Job in the list file (default qual-jobs.txt), then save the log of each step
# and the final Job conditions. Finished Pods on NRP vanish within hours, so save them at once.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 1
out=tmp/tasks/dev/walg-archiver-1222/retention
list=${1:-$out/qual-jobs.txt}
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }
declare -A done_jobs=()
total=$(wc -l <"$list")
while ((${#done_jobs[@]} < total)); do
  while read -r ns job; do
    [[ -n "${done_jobs[$job]:-}" ]] && continue
    state=$(kubectl -n "$ns" get job "$job" \
      -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type} {end}' 2>/dev/null)
    state=${state% }
    case "$state" in
    *Complete* | *Failed*)
      for step in plan restore purge; do
        kubectl -n "$ns" logs "job/$job" -c "$step" >"$out/qual-$job-$step.log" 2>&1
      done
      kubectl -n "$ns" get job "$job" -o yaml >"$out/qual-$job-final.yaml" 2>&1
      log "$job: $state"
      done_jobs[$job]=1
      ;;
    esac
  done <"$list"
  sleep 60
done
log "all done"
