#!/bin/sh
# Stand in for the work of a Job in a probe Pod of a new failure runtime image.
#
# Usage: probe_command.sh
#
# k8s/failure_logging/qualify_runtime.py runs this script under each failure-logging wrapper.
# The script prints whether the command sees the S3 keys, never their values. Then it waits for
# TERM, which the kubelet sends at a Job deadline, and exits with status 143.
#
# Environment:
#   PROBE_SECONDS  Seconds to wait for TERM before the script exits with status 0. Default: 600.

set -u
echo "probe started $(date -u +%H:%M:%SZ)"
if [ -n "${AWS_ACCESS_KEY_ID:-}" ]; then
    echo "command sees the access key ID"
else
    echo "command lacks the access key ID"
fi
if [ -n "${AWS_SECRET_ACCESS_KEY:-}" ]; then
    echo "command sees the secret key"
else
    echo "command lacks the secret key"
fi
# The trap also stops the sleep, so no process keeps the output of the command open.
trap 'echo "command got TERM $(date -u +%H:%M:%SZ)"; kill "${sleeper:-}" 2>/dev/null; exit 143' TERM
sleep "${PROBE_SECONDS:-600}" &
sleeper=$!
echo "probe waits for TERM"
wait "${sleeper}"
