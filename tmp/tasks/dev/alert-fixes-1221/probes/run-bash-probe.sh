#!/bin/sh
# Usage: run-bash-probe.sh LABEL RUNTIME_IMAGE
# Runs the Bash wrapper from the runtime image in the consumer image, with every alert channel
# off, and saves the Pod log. The Pod exits 0 when its script ends.
set -eu
label="$1"
image="$2"
dir="$(cd "$(dirname "$0")" && pwd)"
name="wrapper-race-probe-${label}-$(date -u +%H%M)"
echo "${name}" > "${dir}/bash-${label}-name.txt"
sed -e "s|PROBE_NAME|${name}|g" -e "s|RUNTIME_IMAGE|${image}|g" "${dir}/bash.yaml.tmpl" > "${dir}/bash-${label}.yaml"
kubectl -n ihv-cenic apply -f "${dir}/bash-${label}.yaml"
kubectl -n ihv-cenic wait --for=jsonpath='{.status.phase}'=Succeeded "pod/${name}" --timeout=600s
kubectl -n ihv-cenic logs "pod/${name}" > "${dir}/bash-${label}-log.txt" 2>&1
kubectl -n ihv-cenic delete pod "${name}" --wait=true
echo "done ${name}"
