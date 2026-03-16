#!/usr/bin/env bash
set -euo pipefail

# Launch an ad hoc in-cluster sort job for IHV_UPLOAD/_unsorted.
#
# This script packages the current local sorter script + KML block files into
# a temporary ConfigMap, creates a Job from mcp/k8s/sort-unsorted-job.yaml,
# streams logs, and leaves the Job for inspection. The Job publishes the dated
# text report plus the persistent JSON state snapshot under the configured
# S3 output prefix.

NAMESPACE="${NAMESPACE:-ihv-cenic}"
S3_BUCKET="${S3_BUCKET:-ihv-cenic}"
S3_SOURCE_PREFIX="${S3_SOURCE_PREFIX:-IHV_UPLOAD/_unsorted}"
S3_OUTPUT_PREFIX="${S3_OUTPUT_PREFIX:-_test}"
SAMPLE_DENSITY="${SAMPLE_DENSITY:-10}"
FOLDER_DENSITY="${FOLDER_DENSITY:-10}"
NO_EXIFTOOL="${NO_EXIFTOOL:-0}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="${REPO_ROOT}/mcp/k8s/sort-unsorted-job.yaml"
SORTER="${REPO_ROOT}/scripts/sort_unsorted_media_by_block.py"
KML_DIR="${REPO_ROOT}/GIS/BLOCKS"
KML_KMZ="${REPO_ROOT}/GIS/IHV.kmz"
asset_kml_dir="${KML_DIR}"
temp_kml_dir=""

if [[ ! -f "${TEMPLATE}" ]]; then
  echo "Missing Job template: ${TEMPLATE}" >&2
  exit 1
fi
if [[ ! -f "${SORTER}" ]]; then
  echo "Missing sorter script: ${SORTER}" >&2
  exit 1
fi
if [[ ! -f "${KML_KMZ}" && ! -d "${KML_DIR}" ]]; then
  echo "Missing KML source: expected ${KML_KMZ} or ${KML_DIR}" >&2
  exit 1
fi

stamp="$(date -u +%Y%m%d%H%M%S)"
job_name="ihv-sort-unsorted-${stamp}"
configmap_name="ihv-sort-unsorted-assets-${stamp}"
rendered_yaml="$(mktemp)"

cleanup_tmp() {
  rm -f "${rendered_yaml}"
  if [[ -n "${temp_kml_dir}" ]]; then
    rm -rf "${temp_kml_dir}"
  fi
}
trap cleanup_tmp EXIT

if [[ -f "${KML_KMZ}" ]]; then
  if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 is required to extract placemarks from ${KML_KMZ}" >&2
    exit 1
  fi

  temp_kml_dir="$(mktemp -d)"
  if ! python3 - "${KML_KMZ}" "${temp_kml_dir}" <<'PY'
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

kmz_path = Path(sys.argv[1])
output_dir = Path(sys.argv[2])

with zipfile.ZipFile(kmz_path) as archive:
    root = ET.fromstring(archive.read("doc.kml"))

name_counts: dict[str, int] = {}
written = 0

for placemark in root.iter():
    if not placemark.tag.lower().endswith("placemark"):
        continue

    raw_name = None
    polygon_points = 0
    for child in placemark.iter():
        tag = child.tag.lower()
        if tag.endswith("name") and raw_name is None:
            text = (child.text or "").strip()
            if text:
                raw_name = text
        elif tag.endswith("coordinates"):
            text = (child.text or "").strip()
            if text:
                polygon_points = max(
                    polygon_points,
                    len([chunk for chunk in text.replace("\n", " ").split() if chunk]),
                )

    if polygon_points < 3:
        continue

    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name or "placemark")
    safe_name = safe_name.strip("._-") or "placemark"
    name_counts[safe_name] = name_counts.get(safe_name, 0) + 1
    if name_counts[safe_name] > 1:
        safe_name = f"{safe_name}_{name_counts[safe_name]}"

    kml_root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = ET.SubElement(kml_root, "Document")
    document.append(placemark)
    ET.ElementTree(kml_root).write(
        output_dir / f"{safe_name}.kml",
        encoding="utf-8",
        xml_declaration=True,
    )
    written += 1

if written == 0:
    raise SystemExit(f"No polygon placemarks found in {kmz_path}")

print(written)
PY
  then
    echo "Failed to extract block polygons from ${KML_KMZ}" >&2
    exit 1
  fi

  asset_kml_dir="${temp_kml_dir}"
  echo "Using KML assets extracted from ${KML_KMZ}"
fi

echo "Creating ConfigMap ${configmap_name} in namespace ${NAMESPACE}"
kml_files=("${asset_kml_dir}"/*.kml)
if [[ ${#kml_files[@]} -eq 0 ]]; then
  echo "No KML files found in ${asset_kml_dir}" >&2
  exit 1
fi

configmap_args=(
  --from-file="sort_unsorted_media_by_block.py=${SORTER}"
)
for kml in "${kml_files[@]}"; do
  base_name="$(basename "${kml}")"
  # ConfigMap keys must match [-._a-zA-Z0-9]+, so normalize spaces and symbols.
  key_name="$(printf '%s' "${base_name}" | tr ' ' '_' | tr -c 'A-Za-z0-9._-' '_')"
  configmap_args+=("--from-file=${key_name}=${kml}")
done

kubectl -n "${NAMESPACE}" create configmap "${configmap_name}" \
  "${configmap_args[@]}" \
  >/dev/null

sed \
  -e "s/__JOB_NAME__/${job_name}/g" \
  -e "s/__NAMESPACE__/${NAMESPACE}/g" \
  -e "s/__ASSET_CONFIGMAP__/${configmap_name}/g" \
  -e "s|__S3_BUCKET__|${S3_BUCKET}|g" \
  -e "s|__S3_SOURCE_PREFIX__|${S3_SOURCE_PREFIX}|g" \
  -e "s|__S3_OUTPUT_PREFIX__|${S3_OUTPUT_PREFIX}|g" \
  -e "s|__SAMPLE_DENSITY__|${SAMPLE_DENSITY}|g" \
  -e "s|__FOLDER_DENSITY__|${FOLDER_DENSITY}|g" \
  -e "s|__NO_EXIFTOOL__|${NO_EXIFTOOL}|g" \
  "${TEMPLATE}" > "${rendered_yaml}"

echo "Creating Job ${job_name}"
kubectl apply -f "${rendered_yaml}" >/dev/null

echo "Job submitted: ${job_name}"
echo "Waiting for pod to start..."
for _ in $(seq 1 60); do
  pod_name="$(kubectl -n "${NAMESPACE}" get pods -l job-name="${job_name}" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
  if [[ -n "${pod_name}" ]]; then
    break
  fi
  sleep 2
done

if [[ -z "${pod_name:-}" ]]; then
  echo "Pod did not appear for job ${job_name}" >&2
  exit 2
fi

echo "Streaming logs from pod ${pod_name}"
log_stream_ok=0
for _ in $(seq 1 60); do
  if kubectl -n "${NAMESPACE}" logs -f "${pod_name}" --pod-running-timeout=10m; then
    log_stream_ok=1
    break
  fi

  phase="$(kubectl -n "${NAMESPACE}" get pod "${pod_name}" -o jsonpath='{.status.phase}' 2>/dev/null || true)"
  wait_reason="$(kubectl -n "${NAMESPACE}" get pod "${pod_name}" -o jsonpath='{.status.containerStatuses[0].state.waiting.reason}' 2>/dev/null || true)"

  if [[ "${phase}" == "Pending" || "${wait_reason}" == "ContainerCreating" || "${wait_reason}" == "PodInitializing" ]]; then
    echo "Pod not ready for log streaming yet (phase=${phase:-unknown}, reason=${wait_reason:-unknown}); retrying..."
    sleep 2
    continue
  fi

  echo "Failed to stream logs from pod ${pod_name} (phase=${phase:-unknown}, reason=${wait_reason:-unknown})" >&2
  exit 3
done

if [[ "${log_stream_ok}" -ne 1 ]]; then
  echo "Timed out waiting to stream logs from pod ${pod_name}" >&2
  exit 3
fi

echo "\nJob status:"
kubectl -n "${NAMESPACE}" get job "${job_name}" -o wide

echo "\nCleanup when done reviewing:"
echo "  kubectl -n ${NAMESPACE} delete job ${job_name}"
echo "  kubectl -n ${NAMESPACE} delete configmap ${configmap_name}"
