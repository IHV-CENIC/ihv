#!/usr/bin/env bash
set -euo pipefail

log() {
  echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

die() {
  log "ERROR: $*"
  exit 1
}

write_versions_json() {
  local dst="$1"
  mkdir -p "$(dirname "$dst")"

  python3 - <<'PY' >"$dst"
import json
import os
import platform
import sys
import ssl
import urllib.request


def _safe_import_torch():
  try:
    import torch  # type: ignore

    return {
      "version": getattr(torch, "__version__", None),
      "cuda_version": getattr(getattr(torch, "version", None), "cuda", None),
      "cuda_is_available": bool(torch.cuda.is_available()),
      "cuda_device_0": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
  except Exception as exc:
    return {"error": str(exc)}


def _safe_import_nerfstudio():
  try:
    import nerfstudio  # type: ignore

    return {
      "version": getattr(nerfstudio, "__version__", None),
    }
  except Exception as exc:
    return {"error": str(exc)}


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

    want_image = os.environ.get("TRAIN_IMAGE")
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
  "scene_id": os.environ.get("SCENE_ID"),
  "run_id": os.environ.get("RUN_ID"),
  "method": os.environ.get("METHOD"),
  "ns_method": os.environ.get("NS_METHOD"),
  "container": {
    "image": os.environ.get("TRAIN_IMAGE"),
    "k8s": _safe_k8s_image_id(),
  },
  "nerfstudio_git_ref": os.environ.get("NERFSTUDIO_GIT_REF"),
  "torch_cuda_index_url": os.environ.get("TORCH_CUDA_INDEX_URL"),
  "python": {
    "version": sys.version,
    "platform": platform.platform(),
  },
  "torch": _safe_import_torch(),
  "nerfstudio": _safe_import_nerfstudio(),
  "env": {
    "TRAIN_IMAGE": os.environ.get("TRAIN_IMAGE"),
    "K8S_POD_NAME": os.environ.get("K8S_POD_NAME"),
    "K8S_NAMESPACE": os.environ.get("K8S_NAMESPACE"),
    "NS_DATASET_DIR": os.environ.get("NS_DATASET_DIR"),
    "NS_OUTPUT_ROOT": os.environ.get("NS_OUTPUT_ROOT"),
    "NS_OUTPUT_DIR": os.environ.get("NS_OUTPUT_DIR"),
    "NS_PROCESS_ARGS": os.environ.get("NS_PROCESS_ARGS"),
    "NS_TRAIN_ARGS": os.environ.get("NS_TRAIN_ARGS"),
  },
}

print(json.dumps(data, indent=2, sort_keys=True))
PY
}

find_first_colmap_model_dir() {
  local sparse_root="$1"

  # Heuristic: COLMAP mapper outputs `sparse/<model_id>/`.
  # Prefer `0` if present; otherwise take the first directory.
  if [[ -d "${sparse_root}/0" ]]; then
    echo "${sparse_root}/0"
    return 0
  fi

  find "$sparse_root" -maxdepth 1 -mindepth 1 -type d | sort | head -n 1
}

maybe_upload_s3() {
  local src_dir="$1"

  if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
    log "UPLOAD_S3!=1; skipping S3 upload"
    return 0
  fi

  if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
    log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
    return 0
  fi

  local dst="s3://${S3_BUCKET%/}/${S3_PREFIX_OUT#/}"
  log "Uploading outputs to ${dst}"

  local args=(s3 sync --only-show-errors "$src_dir" "$dst")
  if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
    args+=(--endpoint-url "$S3_ENDPOINT_URL")
  fi

  aws "${args[@]}"
}

run_nerfstudio() {
  mkdir -p /work/logs

  local images_dir="${IMAGES_DIR:-/work/input/images}"
  local db_path="${COLMAP_DB_PATH:-/work/colmap/database.db}"
  local sparse_root="${COLMAP_SPARSE_ROOT:-/work/colmap/sparse}"

  [[ -d "$images_dir" ]] || die "Images dir not found: ${images_dir}"
  [[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
  [[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

  local model_dir
  model_dir="$(find_first_colmap_model_dir "$sparse_root")"
  [[ -n "$model_dir" && -d "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

  log "Found COLMAP model: ${model_dir}"

  # Nerfstudio dataset layout we create on the shared PVC.
  local dataset_dir="${NS_DATASET_DIR:-/work/train/nerfstudio}"
  local dataset_images_dir="${dataset_dir}/images"
  local dataset_colmap_model_dir_rel="colmap/sparse/0"
  local dataset_colmap_model_dir_abs="${dataset_dir}/${dataset_colmap_model_dir_rel}"
  mkdir -p "$dataset_dir"

  # Use a symlink for images to avoid duplicating large files on the PVC.
  if [[ ! -e "$dataset_images_dir" ]]; then
    ln -s "$images_dir" "$dataset_images_dir"
  fi

  mkdir -p "$dataset_colmap_model_dir_abs"
  rsync -a --delete "${model_dir%/}/" "${dataset_colmap_model_dir_abs%/}/"

  log "Creating Nerfstudio dataset (skip COLMAP; reuse existing model)"
  # Note: `ns-process-data images` supports `--skip-colmap` and `--colmap-model-path`.
  ns-process-data images \
    --data "$dataset_images_dir" \
    --output-dir "$dataset_dir" \
    --skip-colmap \
    --colmap-model-path "$dataset_colmap_model_dir_rel" \
    ${NS_PROCESS_ARGS:-} 2>&1 | tee "/work/logs/ns-process-data.log"

  local ns_method="${NS_METHOD:-splatfacto}"
  local output_root="${NS_OUTPUT_ROOT:-/work/out}"
  local output_dir="${NS_OUTPUT_DIR:-${output_root%/}/nerfstudio}"
  mkdir -p "$output_dir"

  # Record environment + key versions into artifacts for reproducibility.
  write_versions_json "/work/logs/versions.json"
  write_versions_json "${output_dir%/}/metadata/versions.json"

  local experiment_name="${NS_EXPERIMENT_NAME:-${SCENE_ID:-scene}}"
  local timestamp="${NS_TIMESTAMP:-${RUN_ID:-run}}"

  # Checkpoint configuration
  local checkpoint_interval="${SAVE_CHECKPOINT_INTERVAL:-5000}"
  local max_checkpoints="${MAX_NUM_CHECKPOINTS:-3}"
  local checkpoint_args=""
  
  if [[ -n "$checkpoint_interval" && "$checkpoint_interval" != "0" ]]; then
    log "Enabling periodic checkpoints: interval=${checkpoint_interval}, max_num=${max_checkpoints}"
    # Nerfstudio saves checkpoints every N steps (configured via logging.steps-per-save)
    # and keeps the last max_num_iterations checkpoints
    checkpoint_args="--logging.steps-per-save ${checkpoint_interval} --logging.max-num-checkpoints ${max_checkpoints}"
  else
    log "Periodic checkpoints disabled (only final model will be saved)"
  fi

  log "Training Nerfstudio method=${ns_method} output_dir=${output_dir}"
  ns-train "$ns_method" \
    --data "$dataset_dir" \
    --output-dir "$output_dir" \
    --experiment-name "$experiment_name" \
    --timestamp "$timestamp" \
    --viewer.quit-on-train-completion True \
    ${checkpoint_args} \
    ${NS_TRAIN_ARGS:-} 2>&1 | tee "/work/logs/train.log"

  # Optional: export additional artifacts beyond default Nerfstudio outputs
  # Check if exports are requested via EXPORT_ARTIFACTS env var
  if [[ "${EXPORT_ARTIFACTS:-0}" == "1" ]]; then
    log "Exporting additional artifacts..."
    
    # Find the config file from the training run
    local config_path="${output_dir}/${experiment_name}/${ns_method}/${timestamp}/config.yml"
    
    if [[ -f "$config_path" ]]; then
      local export_dir="${output_root%/}/exports"
      mkdir -p "$export_dir"
      
      # Export point cloud (if supported by method)
      if [[ "${EXPORT_POINT_CLOUD:-1}" == "1" ]]; then
        log "Exporting point cloud..."
        ns-export pointcloud \
          --load-config "$config_path" \
          --output-dir "$export_dir" \
          ${EXPORT_POINT_CLOUD_ARGS:-} 2>&1 | tee -a "/work/logs/export-pointcloud.log" || log "Point cloud export failed (may not be supported by method)"
      fi
      
      # Export Gaussian splat PLY (for splatfacto)
      if [[ "${EXPORT_GAUSSIAN_SPLAT:-1}" == "1" && "$ns_method" == "splatfacto" ]]; then
        log "Exporting Gaussian splat..."
        ns-export gaussian-splat \
          --load-config "$config_path" \
          --output-dir "$export_dir" \
          ${EXPORT_GAUSSIAN_SPLAT_ARGS:-} 2>&1 | tee -a "/work/logs/export-gaussian-splat.log" || log "Gaussian splat export failed"
      fi
      
      # Export renders/video (if requested)
      if [[ "${EXPORT_VIDEO:-0}" == "1" ]]; then
        log "Exporting video renders..."
        # Note: ns-render requires camera path specification
        # Users should provide custom camera path via EXPORT_VIDEO_ARGS
        ns-render camera-path \
          --load-config "$config_path" \
          --output-path "${export_dir}/render.mp4" \
          ${EXPORT_VIDEO_ARGS:---camera-path-filename camera_path.json} 2>&1 | tee -a "/work/logs/export-video.log" || log "Video export failed (camera path may be missing)"
      fi
    else
      log "WARNING: config.yml not found at ${config_path}; skipping exports"
    fi
  fi

  maybe_upload_s3 "$output_dir"
}

run_custom() {
  mkdir -p /work/logs /work/out

  local sparse_root="${COLMAP_SPARSE_ROOT:-/work/colmap/sparse}"
  local db_path="${COLMAP_DB_PATH:-/work/colmap/database.db}"

  [[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
  [[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

  local model_dir
  model_dir="$(find_first_colmap_model_dir "$sparse_root")"
  [[ -n "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

  log "Found COLMAP model: ${model_dir}"

  if [[ -z "${TRAIN_CMD:-}" ]]; then
    die "TRAIN_CMD is not set. Provide a trainer command, e.g. TRAIN_CMD='python train.py --help'"
  fi

  log "Running TRAIN_CMD"
  bash -lc "$TRAIN_CMD" 2>&1 | tee "/work/logs/train.log"

  write_versions_json "/work/logs/versions.json"
  write_versions_json "/work/out/metadata/versions.json"

  maybe_upload_s3 "/work/out"
}

main() {
  local method="${METHOD:-nerfstudio}"
  case "$method" in
    nerfstudio)
      run_nerfstudio
      ;;
    custom)
      run_custom
      ;;
    *)
      die "Unknown METHOD: ${method} (expected 'nerfstudio' or 'custom')"
      ;;
  esac

  log "Training stage complete"
}

main "$@"
