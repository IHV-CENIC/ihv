#!/usr/bin/env bash
set -euo pipefail

# Purpose: Apply the map stack manifests at pinned image digests and verify every rollout.
# Usage: MAP_FRONTEND_IMAGE=... MAP_BETTER_AUTH_IMAGE=... ./map/scripts/deploy_map_stack.sh
# Environment: MAP_FRONTEND_IMAGE, MAP_BETTER_AUTH_IMAGE, MAP_FIELD_CAPTURE_IMAGE,
#   MAP_FIELD_CAPTURE_STT_IMAGE, MAP_FIELD_CAPTURE_WORKER_IMAGE, and MAP_SENSOR_INGESTION_IMAGE
#   must all name a sha256 digest rather than a tag. MAP_NAMESPACE selects the namespace.
#   MAP_SENSOR_MIGRATION_JOURNAL retains migration identities across retries.
#   MAP_SENSOR_MIGRATION_BOOTSTRAP=true permits a first install with no sensor API.
#   MAP_FIELD_CAPTURE_MIGRATION_JOB names the completed schema Job for this API digest.
#   MAP_PUBLIC_URL sets the base URL of the CILogon callback check.
# Side effects: Applies the rendered manifests, waits for every rollout, then confirms each
#   Deployment kept the requested digest.
# Exit: 2 for a missing variable, a tag instead of a digest, or an unrendered placeholder.
#   1 when a rollout did not keep the requested digest.

namespace="${MAP_NAMESPACE:-ihv-cenic}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${MAP_FRONTEND_IMAGE:?Set MAP_FRONTEND_IMAGE to the digest emitted by build_frontend_image_in_k8s.sh.}"
: "${MAP_BETTER_AUTH_IMAGE:?Set MAP_BETTER_AUTH_IMAGE to the auth image digest emitted by build_runtime_image_in_k8s.sh.}"
: "${MAP_FIELD_CAPTURE_IMAGE:?Set MAP_FIELD_CAPTURE_IMAGE to the API digest emitted by build_runtime_image_in_k8s.sh.}"
: "${MAP_FIELD_CAPTURE_STT_IMAGE:?Set MAP_FIELD_CAPTURE_STT_IMAGE to the STT digest emitted by build_runtime_image_in_k8s.sh.}"
: "${MAP_FIELD_CAPTURE_WORKER_IMAGE:?Set MAP_FIELD_CAPTURE_WORKER_IMAGE to the API digest emitted by build_runtime_image_in_k8s.sh.}"
: "${MAP_SENSOR_INGESTION_IMAGE:?Set MAP_SENSOR_INGESTION_IMAGE to the sensor digest emitted by build_runtime_image_in_k8s.sh.}"

if [[ ! "${MAP_FRONTEND_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_FRONTEND_IMAGE must be an immutable image digest, not a tag: ${MAP_FRONTEND_IMAGE}" >&2
  exit 2
fi
if [[ ! "${MAP_BETTER_AUTH_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_BETTER_AUTH_IMAGE must be an immutable image digest, not a tag: ${MAP_BETTER_AUTH_IMAGE}" >&2
  exit 2
fi
if [[ ! "${MAP_FIELD_CAPTURE_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_FIELD_CAPTURE_IMAGE must be an immutable image digest, not a tag: ${MAP_FIELD_CAPTURE_IMAGE}" >&2
  exit 2
fi
if [[ ! "${MAP_FIELD_CAPTURE_STT_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_FIELD_CAPTURE_STT_IMAGE must be an immutable image digest, not a tag: ${MAP_FIELD_CAPTURE_STT_IMAGE}" >&2
  exit 2
fi
if [[ ! "${MAP_FIELD_CAPTURE_WORKER_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_FIELD_CAPTURE_WORKER_IMAGE must be an immutable image digest, not a tag: ${MAP_FIELD_CAPTURE_WORKER_IMAGE}" >&2
  exit 2
fi
if [[ ! "${MAP_SENSOR_INGESTION_IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]; then
  echo "MAP_SENSOR_INGESTION_IMAGE must be an immutable image digest, not a tag: ${MAP_SENSOR_INGESTION_IMAGE}" >&2
  exit 2
fi

rendered_frontend_manifest="$(mktemp)"
rendered_auth_manifest="$(mktemp)"
rendered_field_capture_manifest="$(mktemp)"
rendered_field_capture_stt_manifest="$(mktemp)"
rendered_sensor_ingestion_manifest="$(mktemp)"
rendered_sensor_migration_manifest="$(mktemp)"
rendered_field_capture_migration_manifest="$(mktemp)"
trap 'rm -f "$rendered_frontend_manifest" "$rendered_auth_manifest" "$rendered_field_capture_manifest" "$rendered_field_capture_stt_manifest" "$rendered_sensor_ingestion_manifest" "$rendered_sensor_migration_manifest" "$rendered_field_capture_migration_manifest"' EXIT
sed "s|__MAP_FRONTEND_IMAGE__|${MAP_FRONTEND_IMAGE}|g" \
  "$repo_root/map/k8s/map-frontend.yaml" >"$rendered_frontend_manifest"
sed "s|__MAP_BETTER_AUTH_IMAGE__|${MAP_BETTER_AUTH_IMAGE}|g" \
  "$repo_root/map/k8s/better-auth.yaml" >"$rendered_auth_manifest"
sed "s|__MAP_FIELD_CAPTURE_IMAGE__|${MAP_FIELD_CAPTURE_IMAGE}|g" \
  "$repo_root/map/k8s/field-capture.yaml" >"$rendered_field_capture_manifest"
sed -e "s|__MAP_FIELD_CAPTURE_STT_IMAGE__|${MAP_FIELD_CAPTURE_STT_IMAGE}|g" \
  -e "s|__MAP_FIELD_CAPTURE_WORKER_IMAGE__|${MAP_FIELD_CAPTURE_WORKER_IMAGE}|g" \
  "$repo_root/map/k8s/field-capture-stt.yaml" >"$rendered_field_capture_stt_manifest"
sed "s|__MAP_SENSOR_INGESTION_IMAGE__|${MAP_SENSOR_INGESTION_IMAGE}|g" \
  "$repo_root/ingestion/deploy/sensors/k8s/sensor-ingestion.yaml" >"$rendered_sensor_ingestion_manifest"
sed "s|__MAP_SENSOR_INGESTION_IMAGE__|${MAP_SENSOR_INGESTION_IMAGE}|g" \
  "$repo_root/ingestion/deploy/sensors/k8s/sensor-schema-migration.yaml" >"$rendered_sensor_migration_manifest"
sed "s|__MAP_FIELD_CAPTURE_IMAGE__|${MAP_FIELD_CAPTURE_IMAGE}|g" \
  "$repo_root/map/k8s/field-capture-schema-migration.yaml" >"$rendered_field_capture_migration_manifest"

if grep -Fq '__MAP_FRONTEND_IMAGE__' "$rendered_frontend_manifest"; then
  echo "Frontend manifest image placeholder was not rendered." >&2
  exit 2
fi
if grep -Fq '__MAP_BETTER_AUTH_IMAGE__' "$rendered_auth_manifest"; then
  echo "Better Auth manifest image placeholder was not rendered." >&2
  exit 2
fi
if grep -Fq '__MAP_FIELD_CAPTURE_IMAGE__' "$rendered_field_capture_manifest"; then
  echo "Field-capture manifest image placeholder was not rendered." >&2
  exit 2
fi
if grep -Fq '__MAP_FIELD_CAPTURE_' "$rendered_field_capture_stt_manifest"; then
  echo "Field-capture STT manifest image placeholders were not rendered." >&2
  exit 2
fi
if grep -Fq '__MAP_SENSOR_INGESTION_IMAGE__' "$rendered_sensor_ingestion_manifest" "$rendered_sensor_migration_manifest"; then
  echo "Sensor-ingestion manifest image placeholder was not rendered." >&2
  exit 2
fi

# Keep the journal across retries so an uncertain response cannot start another migration.
: "${MAP_FIELD_CAPTURE_MIGRATION_JOB:?Set MAP_FIELD_CAPTURE_MIGRATION_JOB to the completed field-capture schema Job for this release.}"
PYTHONPATH="$repo_root${PYTHONPATH:+:$PYTHONPATH}" "${PYTHON:-python3}" -m map.scripts.verify_field_capture_migration \
  --manifest "$rendered_field_capture_migration_manifest" --job "$MAP_FIELD_CAPTURE_MIGRATION_JOB" --namespace "$namespace"
: "${MAP_SENSOR_MIGRATION_JOURNAL:?Set MAP_SENSOR_MIGRATION_JOURNAL to a new persistent directory for this deployment.}"
migration_args=(--manifest "$rendered_sensor_migration_manifest" --journal "$MAP_SENSOR_MIGRATION_JOURNAL" --namespace "$namespace")
if [[ "${MAP_SENSOR_MIGRATION_BOOTSTRAP:-false}" == true ]]; then
  migration_args+=(--bootstrap)
fi
PYTHONPATH="$repo_root${PYTHONPATH:+:$PYTHONPATH}" "${PYTHON:-python3}" -m k8s.migrations.sensor_migration_deploy "${migration_args[@]}"

MAP_NAMESPACE="$namespace" "$repo_root/map/scripts/deploy_titiler.sh"
kubectl -n "$namespace" apply -f "$rendered_auth_manifest"
kubectl -n "$namespace" apply -f "$rendered_field_capture_manifest"
kubectl -n "$namespace" apply -f "$rendered_field_capture_stt_manifest"
kubectl -n "$namespace" apply -f "$rendered_sensor_ingestion_manifest"
kubectl -n "$namespace" apply -f "$rendered_frontend_manifest"

kubectl -n "$namespace" rollout status deployment/map-titiler --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-better-auth --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-field-capture-api --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-sensor-ingestion --timeout=180s
kubectl -n "$namespace" rollout status deployment/map-frontend --timeout=180s

deployed_image="$(kubectl -n "$namespace" get deployment/map-frontend \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="nginx")].image}')"
if [[ "$deployed_image" != "$MAP_FRONTEND_IMAGE" ]]; then
  echo "map-frontend rollout did not retain requested image digest: $deployed_image" >&2
  exit 1
fi

deployed_auth_image="$(kubectl -n "$namespace" get deployment/map-better-auth \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="auth")].image}')"
if [[ "$deployed_auth_image" != "$MAP_BETTER_AUTH_IMAGE" ]]; then
  echo "map-better-auth rollout did not retain requested image digest: $deployed_auth_image" >&2
  exit 1
fi

deployed_field_capture_image="$(kubectl -n "$namespace" get deployment/map-field-capture-api \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="api")].image}')"
if [[ "$deployed_field_capture_image" != "$MAP_FIELD_CAPTURE_IMAGE" ]]; then
  echo "map-field-capture-api rollout did not retain requested image digest: $deployed_field_capture_image" >&2
  exit 1
fi

deployed_stt_image="$(kubectl -n "$namespace" get deployment/map-field-capture-stt \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="stt")].image}')"
if [[ "$deployed_stt_image" != "$MAP_FIELD_CAPTURE_STT_IMAGE" ]]; then
  echo "map-field-capture-stt did not retain requested image digest: $deployed_stt_image" >&2
  exit 1
fi

deployed_worker_image="$(kubectl -n "$namespace" get deployment/map-field-capture-media-worker \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="worker")].image}')"
if [[ "$deployed_worker_image" != "$MAP_FIELD_CAPTURE_WORKER_IMAGE" ]]; then
  echo "map-field-capture-media-worker did not retain requested image digest: $deployed_worker_image" >&2
  exit 1
fi

deployed_sensor_ingestion_image="$(kubectl -n "$namespace" get deployment/map-sensor-ingestion \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="api")].image}')"
if [[ "$deployed_sensor_ingestion_image" != "$MAP_SENSOR_INGESTION_IMAGE" ]]; then
  echo "map-sensor-ingestion did not retain requested image digest: $deployed_sensor_ingestion_image" >&2
  exit 1
fi

python3 "$repo_root/map/scripts/verify_cilogon_callback.py" \
  --base-url "${MAP_PUBLIC_URL:-https://map-ihv-cenic.nrp-nautilus.io}"
