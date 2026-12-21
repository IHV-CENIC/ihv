#!/bin/sh
# Usage: run-probe.sh KIND LABEL RUNTIME_IMAGE  (KIND is rclone or python)
# Starts a probe Pod, deletes it gracefully to stand in for a Job deadline, and reads the bundle back.
set -eu
kind="$1"
label="$2"
image="$3"
dir="$(cd "$(dirname "$0")" && pwd)"
name="keys-probe-${kind}-${label}-$(date -u +%H%M)"
echo "${name}" > "${dir}/${kind}-${label}-name.txt"
sed -e "s|PROBE_NAME|${name}|g" -e "s|RUNTIME_IMAGE|${image}|g" "${dir}/${kind}.yaml.tmpl" > "${dir}/${kind}-${label}.yaml"
kubectl -n ihv-cenic apply -f "${dir}/${kind}-${label}.yaml"
kubectl -n ihv-cenic wait --for=condition=Ready "pod/${name}" --timeout=300s
kubectl -n ihv-cenic logs -f "pod/${name}" > "${dir}/${kind}-${label}-log.txt" 2>&1 &
logs_pid=$!
sleep 10
started=$(date +%s)
kubectl -n ihv-cenic delete pod "${name}" --wait=true
echo "delete_seconds=$(( $(date +%s) - started ))" > "${dir}/${kind}-${label}-delete.txt"
wait "${logs_pid}" || true
readback="${name}-rb"
sed -e "s|READBACK_NAME|${readback}|g" -e "s|PROBE_NAME|${name}|g" "${dir}/readback.yaml.tmpl" > "${dir}/${kind}-${label}-readback.yaml"
kubectl -n ihv-cenic apply -f "${dir}/${kind}-${label}-readback.yaml"
kubectl -n ihv-cenic wait --for=jsonpath='{.status.phase}'=Succeeded "pod/${readback}" --timeout=300s
kubectl -n ihv-cenic logs "pod/${readback}" > "${dir}/${kind}-${label}-readback.txt" 2>&1
kubectl -n ihv-cenic delete pod "${readback}" --wait=true
echo "done ${name}"
