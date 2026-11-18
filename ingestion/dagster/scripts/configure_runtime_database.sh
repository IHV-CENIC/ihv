#!/usr/bin/env bash
set -euo pipefail
# Purpose: Initialize Dagster's scoped database role and Secret inside Kubernetes.
# Usage: ingestion/dagster/scripts/configure_runtime_database.sh
# Environment: DAGSTER_NAMESPACE selects the project namespace (default ihv-cenic).
# Side effects: Creates a bounded operator Job and preserves an existing runtime password.
# Outputs: Reports only the Job name, role name, and number of owned application tables.
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
namespace="${DAGSTER_NAMESPACE:-ihv-cenic}"
python_bin="${IHV_PYTHON:-$repo_root/.venv/bin/python}"
source_file="$repo_root/ingestion/dagster/runtime_database_role.py"
source_hash="$(shasum -a 256 "$source_file" | cut -c1-12)"
config_name="map-dagster-runtime-role-code-$source_hash"
mkdir -p "$repo_root/tmp"
work_dir="$(mktemp -d "$repo_root/tmp/dagster-runtime-role.XXXXXX")"
trap 'rm -rf "$work_dir"' EXIT
kubectl -n "$namespace" create configmap "$config_name" \
  --from-file="runtime_database_role.py=$source_file" --dry-run=client -o yaml | kubectl -n "$namespace" apply -f -
"$python_bin" - "$repo_root/ingestion/dagster/k8s/runtime-database-role.job.yaml" "$namespace" "$config_name" "$work_dir" <<'PY'
from pathlib import Path
import sys
import yaml
source, namespace, config, directory = sys.argv[1:]
resources=[]
for obj in yaml.safe_load_all(Path(source).read_text().replace('__RUNTIME_ROLE_CONFIG__', config)):
    obj['metadata']['namespace']=namespace
    for subject in obj.get('subjects', []):
        subject['namespace']=namespace
    if obj['kind']=='Job':
        Path(directory,'job.yaml').write_text(yaml.safe_dump(obj))
    else:
        resources.append(obj)
Path(directory,'resources.yaml').write_text(yaml.safe_dump_all(resources))
PY
kubectl -n "$namespace" create configmap map-dagster-queue-count-code \
  --from-file="dagster_upload_watcher_scaling.py=$repo_root/ingestion/dagster/dagster_upload_watcher_scaling.py" \
  --dry-run=client -o yaml | kubectl -n "$namespace" apply -f -
kubectl -n "$namespace" apply -f "$work_dir/resources.yaml"
job="$(kubectl -n "$namespace" create -f "$work_dir/job.yaml" -o name)"
kubectl -n "$namespace" wait --for=condition=Complete "$job" --timeout=180s
kubectl -n "$namespace" logs "$job" -c initialize
