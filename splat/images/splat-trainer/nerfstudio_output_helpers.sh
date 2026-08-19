#!/usr/bin/env bash

# Purpose: Provide Nerfstudio provenance, failure reports, uploads, and guarded input cleanup.
# Usage: Source pipeline_common.sh first, then source this file from the trainer or standalone
#   runner before recording or finalizing a run.
# Environment: TRAIN_*, CHECKPOINT_UPLOAD_DIR, CLEANUP_INPUTS, RUN_ID, and WORK_DIR configure
#   provenance, checkpoint uploads, diagnostics, and cleanup behavior.
# Inputs/outputs: Writes versions JSON and diagnostic log tails, syncs output/log trees to S3,
#   and may remove only run-scoped scratch inputs when cleanup is explicitly enabled.
# Exit behavior: Propagates provenance and transfer failures; skipped uploads and unsafe cleanup
#   paths remain successful no-ops with operator-facing log messages.
# Notes: Command entrypoints and checkpoint flags live in nerfstudio_command_helpers.sh; required
#   training and optional export policy live in their direct helper owners; input/dataset lifecycle
#   lives in nerfstudio_dataset_helpers.sh; shared upload transport lives in pipeline_common.sh.

# write_versions_json captures the runtime versions and selected environment settings used by a
# Nerfstudio run.
write_versions_json() {
	local dst="$1"
	mkdir -p "$(dirname "$dst")"

	# Use inline Python so the emitted JSON can inspect the live Python environment, Torch, and the
	# in-cluster Pod metadata without depending on jq or extra packaging in the runtime image.
	python3 - <<'PY' >"$dst"
import json
import os
import platform
import ssl
import sys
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
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    ctx = ssl.create_default_context(cafile=ca_path)
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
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
    "TRAIN_S3_CHECKPOINT_EVERY_SECONDS": os.environ.get("TRAIN_S3_CHECKPOINT_EVERY_SECONDS"),
  },
}

print(json.dumps(data, indent=2, sort_keys=True))
PY
}

# maybe_upload_logs_s3 synchronizes the active log directory to S3 when uploads are enabled.
maybe_upload_logs_s3() {
	local dst_base
	if ! dst_base="$(resolve_s3_output_base)"; then
		return 0
	fi

	sync_s3_output_tree \
		"/work/logs" \
		"${dst_base%/}/logs/train" \
		"Uploading logs to ${dst_base%/}/logs/train"
}

# report_failure_context prints a focused failure summary and recent log tails for debugging.
report_failure_context() {
	local stage="$1"
	local status="$2"
	local logs_dir="${3:-${WORK_DIR:-/work}/logs}"
	local extra_message="${4:-}"
	local log_file

	log "ERROR: ${stage} failed with exit ${status}"
	if [[ -n "$extra_message" ]]; then
		printf '%s\n' "$extra_message" >&2
	fi

	for log_file in \
		"${logs_dir%/}/ns-process-data.log" \
		"${logs_dir%/}/train.log" \
		"${logs_dir%/}/export-pointcloud.log" \
		"${logs_dir%/}/export-gaussian-splat.log" \
		"${logs_dir%/}/export-video.log" \
		"${logs_dir%/}/invalid_images.txt"; do
		if [[ -f "$log_file" ]]; then
			log "--- tail ${log_file} ---"
			tail -n 40 "$log_file" >&2 || true
		fi
	done
}

# upload_training_checkpoint synchronizes the current train output and logs for one scheduler tick.
# It logs individual transfer errors so a later successful transfer does not terminate the loop.
upload_training_checkpoint() {
	maybe_upload_s3 "${CHECKPOINT_UPLOAD_DIR:-/work/out}" || log "Checkpoint output upload failed (continuing)"
	maybe_upload_logs_s3 || log "Checkpoint log upload failed (continuing)"
}

# maybe_upload_s3 synchronizes a checkpoint output tree to S3 when uploads are enabled.
maybe_upload_s3() {
	local src_dir="$1"
	local dst_suffix="${2:-}"

	local dst
	if ! dst="$(resolve_s3_output_base)"; then
		return 0
	fi

	if [[ -n "${dst_suffix}" ]]; then
		dst="${dst%/}/${dst_suffix#/}"
	fi

	sync_s3_output_tree \
		"$src_dir" \
		"$dst" \
		"Uploading outputs to ${dst}" \
		"s3_upload_train"
}

# cleanup_inputs removes temporary inputs only when the configured run path is safe to delete.
cleanup_inputs() {
	if [[ "${CLEANUP_INPUTS:-0}" != "1" ]]; then
		return 0
	fi

	local images_dir="$1"
	local colmap_root="$2"
	local run_id="${RUN_ID:-}"

	if [[ -z "$run_id" ]]; then
		log "CLEANUP_INPUTS=1 but RUN_ID is empty; skipping cleanup"
		return 0
	fi

	# Only delete paths rooted under the run-specific scratch tree; this prevents a bad env var
	# from turning cleanup into a broad recursive delete outside the current run.
	for path in "$images_dir" "$colmap_root"; do
		if [[ -n "$path" && "$path" == /work/input/*"/${run_id}/"* ]]; then
			log "Cleaning up ${path}"
			rm -rf "$path"
		else
			log "Skip cleanup for unsafe path: ${path}"
		fi
	done
}
