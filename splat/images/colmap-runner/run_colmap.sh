#!/usr/bin/env bash
set -euo pipefail

log() {
  echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

die() {
  log "ERROR: $*"
  exit 1
}

require() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    die "Missing required env var: ${name}"
  fi
}

write_versions_json() {
  local dst="$1"
  mkdir -p "$(dirname "$dst")"

  python3 - <<'PY' >"$dst"
import json
import os
import platform
import subprocess
import sys
import ssl
import urllib.request


def _cmd(args):
    try:
        return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True).strip()
    except Exception as exc:
        return f"ERROR: {exc}"


  def _safe_k8s_image_id():
    """Best-effort: query Kubernetes API for this Pod and extract imageID (digest)."""
    token_path = "/var/run/secrets/kubernetes.io/serviceaccount/token"
    ca_path = "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
    ns_path = "/var/run/secrets/kubernetes.io/serviceaccount/namespace"

    if not os.path.exists(token_path) or not os.path.exists(ca_path) or not os.path.exists(ns_path):
      return {"available": False}

    try:
      token = open(token_path, "r", encoding="utf-8").read().strip()
      namespace = open(ns_path, "r", encoding="utf-8").read().strip()
      pod_name = os.environ.get("K8S_POD_NAME") or os.environ.get("HOSTNAME")
      if not pod_name:
        return {"available": True, "error": "missing pod name"}

      url = f"https://kubernetes.default.svc/api/v1/namespaces/{namespace}/pods/{pod_name}"
      req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"},
      )
      ctx = ssl.create_default_context(cafile=ca_path)
      with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
        pod = json.load(resp)

      want_image = os.environ.get("COLMAP_IMAGE")
      statuses = ((pod.get("status") or {}).get("containerStatuses") or [])
      chosen = None
      for st in statuses:
        if want_image and st.get("image") == want_image:
          chosen = st
          break
      if chosen is None and statuses:
        chosen = statuses[0]

      return {
        "available": True,
        "pod": {"name": pod_name, "namespace": namespace},
        "image": chosen.get("image") if isinstance(chosen, dict) else None,
        "image_id": chosen.get("imageID") if isinstance(chosen, dict) else None,
      }
    except Exception as exc:
      return {"available": True, "error": str(exc)}


data = {
    "colmap": {
        "version": _cmd(["colmap", "--version"]),
    },
  "container": {
    "image": os.environ.get("COLMAP_IMAGE"),
    "k8s": _safe_k8s_image_id(),
  },
    "python": {
        "version": sys.version,
        "platform": platform.platform(),
    },
    "env": {
        "COLMAP_PRESET": os.environ.get("COLMAP_PRESET"),
        "IMAGES_DIR": os.environ.get("IMAGES_DIR"),
    "COLMAP_IMAGE": os.environ.get("COLMAP_IMAGE"),
    "K8S_POD_NAME": os.environ.get("K8S_POD_NAME"),
    "K8S_NAMESPACE": os.environ.get("K8S_NAMESPACE"),
        "S3_BUCKET": os.environ.get("S3_BUCKET"),
        "S3_PREFIX_IN": os.environ.get("S3_PREFIX_IN"),
        "S3_PREFIX_OUT": os.environ.get("S3_PREFIX_OUT"),
        "S3_ENDPOINT_URL": os.environ.get("S3_ENDPOINT_URL"),
        "RUN_UNDISTORT": os.environ.get("RUN_UNDISTORT"),
    },
}

print(json.dumps(data, indent=2, sort_keys=True))
PY
}

maybe_upload_s3() {
  if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
    log "UPLOAD_S3!=1; skipping S3 upload"
    return 0
  fi

  if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
    log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
    return 0
  fi

  local dst_base="s3://${S3_BUCKET%/}/${S3_PREFIX_OUT#/}"
  local args=(s3 sync --only-show-errors)
  if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    args+=(--endpoint-url "$S3_ENDPOINT_URL")
  fi

  log "Uploading COLMAP artifacts to ${dst_base}"
  aws "${args[@]}" "/work/colmap" "${dst_base%/}/colmap"
  aws "${args[@]}" "/work/logs" "${dst_base%/}/logs/colmap"
}

s3_sync_down() {
  local src="s3://${S3_BUCKET}/${S3_PREFIX_IN}"
  local dst="/work/input/images"

  mkdir -p "$dst"

  local args=(s3 sync "$src" "$dst")
  if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    args+=(--endpoint-url "$S3_ENDPOINT_URL")
  fi

  log "Downloading images: ${src} -> ${dst}"
  aws "${args[@]}"
}

main() {
  mkdir -p /work/logs

  # Record environment + key versions into logs for reproducibility.
  write_versions_json "/work/logs/versions.json"

  if [[ "${SKIP_S3_DOWNLOAD:-0}" != "1" ]]; then
    require S3_BUCKET
    require S3_PREFIX_IN
    s3_sync_down
  else
    log "Skipping S3 download (SKIP_S3_DOWNLOAD=1)"
  fi

  local images_dir="${IMAGES_DIR:-/work/input/images}"
  [[ -d "$images_dir" ]] || die "Images directory not found: ${images_dir}"

  require COLMAP_PRESET

  local config="${COLMAP_CONFIG_PATH:-/opt/splat/configs/colmap.yaml}"
  [[ -f "$config" ]] || die "COLMAP config missing: ${config}"

  # Parse preset values via Python + PyYAML.
  local preset_json
  preset_json="$(
    python3 - <<'PY'
import json
import os
import sys
import yaml

cfg_path = os.environ.get("COLMAP_CONFIG_PATH", "/opt/splat/configs/colmap.yaml")
preset = os.environ.get("COLMAP_PRESET")

with open(cfg_path, "r", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

presets = (cfg or {}).get("presets", {})
if preset not in presets:
    raise SystemExit(f"Unknown COLMAP_PRESET '{preset}'. Available: {', '.join(sorted(presets.keys()))}")

print(json.dumps(presets[preset]))
PY
  )"

  local matching
  matching="$(python3 -c 'import json,os; print(json.loads(os.environ["P"]) ["matching"])' P="$preset_json")"

  local sift_max_image_size
  sift_max_image_size="$(python3 -c 'import json,os; print(json.loads(os.environ["P"]).get("sift_max_image_size", 3200))' P="$preset_json")"

  local sift_max_num_features
  sift_max_num_features="$(python3 -c 'import json,os; print(json.loads(os.environ["P"]).get("sift_max_num_features", 8192))' P="$preset_json")"

  local sift_max_num_matches
  sift_max_num_matches="$(python3 -c 'import json,os; print(json.loads(os.environ["P"]).get("sift_max_num_matches", 32768))' P="$preset_json")"

  local single_camera
  single_camera="$(python3 -c 'import json,os; print(str(json.loads(os.environ["P"]).get("single_camera", True)).lower())' P="$preset_json")"

  local camera_model
  camera_model="$(python3 -c 'import json,os; print(json.loads(os.environ["P"]).get("camera_model", "OPENCV"))' P="$preset_json")"

  mkdir -p /work/colmap

  local db="/work/colmap/database.db"
  local sparse="/work/colmap/sparse"

  log "Running COLMAP feature extraction"
  colmap feature_extractor \
    --database_path "$db" \
    --image_path "$images_dir" \
    --ImageReader.single_camera "$single_camera" \
    --ImageReader.camera_model "$camera_model" \
    --SiftExtraction.max_image_size "$sift_max_image_size" \
    --SiftExtraction.max_num_features "$sift_max_num_features" \
    --SiftMatching.max_num_matches "$sift_max_num_matches" \
    2>&1 | tee "/work/logs/colmap_feature_extractor.log"

  if [[ "$matching" == "sequential" ]]; then
    log "Running COLMAP sequential matching"
    colmap sequential_matcher \
      --database_path "$db" \
      2>&1 | tee "/work/logs/colmap_sequential_matcher.log"
  elif [[ "$matching" == "exhaustive" ]]; then
    log "Running COLMAP exhaustive matching"
    colmap exhaustive_matcher \
      --database_path "$db" \
      2>&1 | tee "/work/logs/colmap_exhaustive_matcher.log"
  else
    die "Unknown matching mode in preset: ${matching}"
  fi

  log "Running COLMAP mapper"
  mkdir -p "$sparse"
  colmap mapper \
    --database_path "$db" \
    --image_path "$images_dir" \
    --output_path "$sparse" \
    2>&1 | tee "/work/logs/colmap_mapper.log"

  if [[ "${RUN_UNDISTORT:-0}" == "1" ]]; then
    local dense="/work/colmap/dense"
    mkdir -p "$dense"

    # Use the first model directory produced by mapper.
    local model_dir
    model_dir="$(find "$sparse" -maxdepth 1 -mindepth 1 -type d | sort | head -n 1)"
    [[ -n "$model_dir" ]] || die "No sparse model output found under ${sparse}"

    log "Running COLMAP image undistorter"
    colmap image_undistorter \
      --image_path "$images_dir" \
      --input_path "$model_dir" \
      --output_path "$dense" \
      --output_type COLMAP \
      2>&1 | tee "/work/logs/colmap_undistorter.log"
  fi

  log "COLMAP stage complete. Outputs under /work/colmap"

  maybe_upload_s3
}

main "$@"
