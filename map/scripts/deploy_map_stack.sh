#!/usr/bin/env bash
set -euo pipefail

# Purpose: Apply the map stack manifests at their pinned image digests and verify every rollout.
# Usage: MAP_FIELD_CAPTURE_MIGRATION_JOB=... MAP_SENSOR_MIGRATION_JOURNAL=... \
#   ./map/scripts/deploy_map_stack.sh
# Pins: each manifest names its image digest. `python3 -m dev.tools.image_pins update NEW
#   --from OLD` moves every reference of one build. A release commits its pins first.
#   `python -m map.scripts.map_stack_images` checks the pins before and after the rollouts.
# Environment: MAP_FIELD_CAPTURE_MIGRATION_JOB names the completed schema Job for the API digest.
#   MAP_SENSOR_MIGRATION_JOURNAL retains migration identities across retries.
#   MAP_SENSOR_MIGRATION_BOOTSTRAP=true permits a first install with no sensor API.
#   MAP_NAMESPACE selects the namespace. MAP_PUBLIC_URL sets the base URL of the CILogon
#   callback check. PYTHON selects an interpreter with PyYAML, python3 by default.
# Side effects: Runs the sensor migration, applies the manifests, waits for every rollout, then
#   confirms each Deployment kept the digest that its manifest names.
# Exit: 2 for a manifest image without a digest, or a migration and its gated containers on
#   two images. 1 for a missing variable, or a Deployment that did not keep the digest of its
#   manifest. Another failed command stops the script with its own exit status.

namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${PYTHON:-python3}"
export PYTHONPATH="$repo_root${PYTHONPATH:+:$PYTHONPATH}"

frontend_manifest=map/k8s/map-frontend.yaml
auth_manifest=map/k8s/better-auth.yaml
field_capture_manifest=map/k8s/field-capture.yaml
field_capture_stt_manifest=map/k8s/field-capture-stt.yaml
field_capture_migration_manifest=map/k8s/field-capture-schema-migration.yaml
sensor_ingestion_manifest=ingestion/deploy/sensors/k8s/sensor-ingestion.yaml
sensor_migration_manifest=ingestion/deploy/sensors/k8s/sensor-schema-migration.yaml

# Refuse a tag, or a split image between a migration and the containers that it gates, before
# any cluster change.
"$python" -m map.scripts.map_stack_images check

# Keep the journal across retries so an uncertain response cannot start another migration.
: "${MAP_FIELD_CAPTURE_MIGRATION_JOB:?Set MAP_FIELD_CAPTURE_MIGRATION_JOB to the completed field-capture schema Job for this release.}"
"$python" -m map.scripts.verify_field_capture_migration \
  --manifest "$repo_root/$field_capture_migration_manifest" \
  --job "$MAP_FIELD_CAPTURE_MIGRATION_JOB" --namespace "$namespace"
: "${MAP_SENSOR_MIGRATION_JOURNAL:?Set MAP_SENSOR_MIGRATION_JOURNAL to a new persistent directory for this deployment.}"
migration_args=(--manifest "$repo_root/$sensor_migration_manifest" --journal "$MAP_SENSOR_MIGRATION_JOURNAL" --namespace "$namespace")
if [[ "${MAP_SENSOR_MIGRATION_BOOTSTRAP:-false}" == true ]]; then
  migration_args+=(--bootstrap)
fi
"$python" -m k8s.migrations.sensor_migration_deploy "${migration_args[@]}"

MAP_NAMESPACE="$namespace" "$repo_root/map/scripts/deploy_titiler.sh"
kubectl -n "$namespace" apply -f "$repo_root/$auth_manifest"
kubectl -n "$namespace" apply -f "$repo_root/$field_capture_manifest"
kubectl -n "$namespace" apply -f "$repo_root/$field_capture_stt_manifest"
kubectl -n "$namespace" apply -f "$repo_root/$sensor_ingestion_manifest"
kubectl -n "$namespace" apply -f "$repo_root/$frontend_manifest"

kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-better-auth --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-field-capture-api --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-sensor-ingestion --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-frontend --timeout=180s

"$python" -m map.scripts.map_stack_images verify --namespace "$namespace"

python3 "$repo_root/map/scripts/verify_cilogon_callback.py" \
  --base-url "${MAP_PUBLIC_URL:-https://map-ihv-cenic.nrp-nautilus.io}"
