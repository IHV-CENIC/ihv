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
  local dst="/work/input/images"
  mkdir -p "$dst"

  local endpoint_args=()
  if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    endpoint_args=(--endpoint-url "$S3_ENDPOINT_URL")
  fi

  # Multi-source support: check for S3_PREFIX_IN_SOURCES (comma-separated list)
  if [[ -n "${S3_PREFIX_IN_SOURCES:-}" ]]; then
    log "Multi-source mode detected: S3_PREFIX_IN_SOURCES=${S3_PREFIX_IN_SOURCES}"
    IFS=',' read -ra SOURCES <<< "$S3_PREFIX_IN_SOURCES"
    
    for prefix in "${SOURCES[@]}"; do
      # Trim whitespace
      prefix="$(echo "$prefix" | xargs)"
      if [[ -z "$prefix" ]]; then
        continue
      fi
      
      local src="s3://${S3_BUCKET}/${prefix}"
      log "Downloading from source: ${src} -> ${dst}"
      aws s3 sync "$src" "$dst" "${endpoint_args[@]}"
    done
  elif [[ -n "${S3_PREFIX_IN:-}" ]]; then
    # Single source mode
    local src="s3://${S3_BUCKET}/${S3_PREFIX_IN}"
    log "Downloading images: ${src} -> ${dst}"
    aws s3 sync "$src" "$dst" "${endpoint_args[@]}"
  else
    die "Neither S3_PREFIX_IN nor S3_PREFIX_IN_SOURCES is set"
  fi
}

extract_video_frames() {
  local images_dir="$1"
  local video_dir="/work/input/videos"
  
  # Check if we have videos to process
  if [[ ! -d "$video_dir" ]]; then
    log "No video directory found at ${video_dir}"
    return 0
  fi
  
  local video_count=$(find "$video_dir" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.avi" -o -iname "*.mkv" \) | wc -l)
  if [[ "$video_count" -eq 0 ]]; then
    log "No video files found in ${video_dir}"
    return 0
  fi
  
  log "Found ${video_count} video file(s) in ${video_dir}"
  log "Extracting frames to ${images_dir}"
  
  # Build extraction command
  local extract_args=(--output "$images_dir")
  
  # Add all video files as input
  local videos=()
  while IFS= read -r -d '' video; do
    videos+=("$video")
  done < <(find "$video_dir" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.avi" -o -iname "*.mkv" \) -print0)
  
  extract_args+=(--input "${videos[@]}")
  
  # Frame extraction rate (default: 1 fps if not specified)
  if [[ -n "${VIDEO_FPS:-}" ]]; then
    extract_args+=(--fps "$VIDEO_FPS")
  elif [[ -n "${VIDEO_FRAME_INTERVAL:-}" ]]; then
    extract_args+=(--interval "$VIDEO_FRAME_INTERVAL")
  else
    # Default: extract at 1 fps
    extract_args+=(--fps 1)
  fi
  
  # Quality setting
  if [[ -n "${VIDEO_FRAME_QUALITY:-}" ]]; then
    extract_args+=(--quality "$VIDEO_FRAME_QUALITY")
  fi
  
  log "Running frame extraction with: python3 /opt/splat/scripts/extract_video_frames.py ${extract_args[*]}"
  
  python3 /opt/splat/scripts/extract_video_frames.py "${extract_args[@]}"
  
  local frame_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" \) | wc -l)
  log "Extracted ${frame_count} frames from ${video_count} video(s)"
}

main() {
  mkdir -p /work/logs

  # COLMAP binaries are linked against Qt; in headless K8s pods we must force an offscreen backend.
  export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"

  # Record environment + key versions into logs for reproducibility.
  write_versions_json "/work/logs/versions.json"

  if [[ "${SKIP_S3_DOWNLOAD:-0}" != "1" ]]; then
    require S3_BUCKET
    # Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
    if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
      die "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)"
    fi
    s3_sync_down
  else
    log "Skipping S3 download (SKIP_S3_DOWNLOAD=1)"
  fi

  local images_dir="${IMAGES_DIR:-/work/input/images}"
  [[ -d "$images_dir" ]] || mkdir -p "$images_dir"
  
  # Extract frames from videos if any exist
  if [[ "${EXTRACT_VIDEO_FRAMES:-0}" == "1" ]]; then
    extract_video_frames "$images_dir"
  fi
  
  # Verify we have images to process
  local image_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" -o -iname "*.jpeg" \) | wc -l)
  if [[ "$image_count" -eq 0 ]]; then
    die "No images found in ${images_dir}. Ensure images are uploaded or video extraction is enabled."
  fi
  log "Processing ${image_count} images from ${images_dir}"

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
  matching="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"])["matching"])')"

  local sift_max_image_size
  sift_max_image_size="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_image_size", 3200))')"

  local sift_max_num_features
  sift_max_num_features="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_num_features", 8192))')"

  local sift_max_num_matches
  sift_max_num_matches="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_num_matches", 32768))')"

  local single_camera
  single_camera="$(P="$preset_json" python3 -c 'import json, os; print(str(json.loads(os.environ["P"]).get("single_camera", True)).lower())')"

  local camera_model
  camera_model="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("camera_model", "OPENCV"))')"

  # COLMAP's default SIFT implementation may use SiftGPU (OpenGL). In headless CPU pods
  # this fails unless explicitly disabled.
  local sift_use_gpu
  sift_use_gpu="$(P="$preset_json" python3 -c 'import json, os; print(1 if bool(json.loads(os.environ["P"]).get("sift_use_gpu", False)) else 0)')"

  local match_use_gpu
  match_use_gpu="$(P="$preset_json" python3 -c 'import json, os; print(1 if bool(json.loads(os.environ["P"]).get("match_use_gpu", False)) else 0)')"

  # CPU SIFT can consume a lot of RAM per thread; keep defaults conservative.
  local sift_num_threads
  sift_num_threads="$(P="$preset_json" python3 -c 'import json, os; print(int(json.loads(os.environ["P"]).get("sift_num_threads", 1)))')"

  local match_num_threads
  match_num_threads="$(P="$preset_json" python3 -c 'import json, os; print(int(json.loads(os.environ["P"]).get("match_num_threads", 1)))')"

  mkdir -p /work/colmap

  local db="/work/colmap/database.db"
  local sparse="/work/colmap/sparse"

  log "Running COLMAP feature extraction"
  colmap feature_extractor \
    --database_path "$db" \
    --image_path "$images_dir" \
    --ImageReader.single_camera "$single_camera" \
    --ImageReader.camera_model "$camera_model" \
    --SiftExtraction.use_gpu "$sift_use_gpu" \
    --SiftExtraction.num_threads "$sift_num_threads" \
    --SiftExtraction.max_image_size "$sift_max_image_size" \
    --SiftExtraction.max_num_features "$sift_max_num_features" \
    2>&1 | tee "/work/logs/colmap_feature_extractor.log"

  if [[ "$matching" == "sequential" ]]; then
    log "Running COLMAP sequential matching"
    colmap sequential_matcher \
      --database_path "$db" \
      --SiftMatching.use_gpu "$match_use_gpu" \
      --SiftMatching.num_threads "$match_num_threads" \
      --SiftMatching.max_num_matches "$sift_max_num_matches" \
      2>&1 | tee "/work/logs/colmap_sequential_matcher.log"
  elif [[ "$matching" == "exhaustive" ]]; then
    log "Running COLMAP exhaustive matching"
    colmap exhaustive_matcher \
      --database_path "$db" \
      --SiftMatching.use_gpu "$match_use_gpu" \
      --SiftMatching.num_threads "$match_num_threads" \
      --SiftMatching.max_num_matches "$sift_max_num_matches" \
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
