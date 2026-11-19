#!/usr/bin/env bash
# Upload a prebuilt Kubernetes image build-context archive to the shared S3 staging bucket.
#
# This helper is used by in-cluster image build wrappers, including
# ingestion/dagster/build_dagster_image_in_k8s.sh, before they launch a Kaniko build Job. The build
# Job reads the archive from S3, expands it into its workspace, builds the requested Dockerfile,
# and pushes the resulting image to the registry.
#
# Upload modes:
#   - auto:  Try local upload first, then fall back to the Kubernetes upload Job. This is the
#            default and is the preferred path for normal operator use.
#   - local: Upload directly with the local aws CLI. Credentials are read from the Kubernetes
#            S3 Secret when AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY are not already set.
#   - k8s:   Put the archive into an immutable ConfigMap and run
#            splat/k8s/jobs/upload-buildctx.job.yaml inside the target namespace.
#
# The local path rewrites in-cluster RGW endpoints such as rook service names to the public NRP
# endpoint because laptop shells cannot reach cluster-internal service DNS. The Kubernetes path
# keeps the Secret endpoint unchanged because the upload pod runs inside the cluster.
#
# Usage:
#   ARCHIVE_PATH=/path/to/buildctx.tgz bash splat/scripts/upload_buildctx_from_archive.sh
#
# Required environment:
#   ARCHIVE_PATH      Local tarball path to upload.
#
# Optional environment:
#   BUILD_CONTEXT_CONFIG_PATH
#                     Partial YAML env profile. Exported values win over this profile.
#                     Shared defaults come from configs/build_context.yaml. Archive-only
#                     destination defaults come from configs/build_context_archive.yaml.
#   K8S_NAMESPACE     Target namespace for the Secret lookup, ConfigMap, and upload Job
#                     (default: ihv-cenic).
#   S3_SECRET_NAME    Secret providing S3 credentials (default: s3-credentials).
#   S3_CONTEXT_BUCKET Bucket that will receive the uploaded tarball (default: ihv-cenic).
#   S3_CONTEXT_KEY    Object key for the uploaded tarball
#                     (default: buildctx/splat-buildctx-latest.tgz).
#   CONFIGMAP_NAME    Legacy override for BUILD_CONTEXT_CONFIGMAP_NAME in Kubernetes mode.
#   JOB_NAME          Legacy override for BUILD_CONTEXT_JOB_NAME in Kubernetes mode.
#                     Custom names are exact. Existing resources cause an error.
#                     Default names receive a unique suffix for each invocation.
#                     The uploader removes its default ConfigMap after a successful Job.
#   BUILD_CONTEXT_UPLOAD_MODE
#                     auto, local, or k8s (default: auto). The local path uses aws CLI and the
#                     repo storage config; k8s preserves the historical upload Job path.
#   LOCAL_S3_ENDPOINT_URL
#                     Endpoint for local aws CLI uploads when the Secret points at an in-cluster
#                     RGW service (default: https://s3-west.nrp-nautilus.io).
#
# Outputs:
#   - Uploads ARCHIVE_PATH to s3://${S3_CONTEXT_BUCKET}/${S3_CONTEXT_KEY}.
#   - Prints the uploaded S3 URL on success.

set -euo pipefail

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"

# shellcheck source=./kubectl_runtime.sh
source "${repo_root}/splat/scripts/kubectl_runtime.sh"
# shellcheck source=./manifest_rendering.sh
source "${repo_root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=./kubernetes_manifest_jobs.sh
source "${repo_root}/splat/scripts/kubernetes_manifest_jobs.sh"
ensure_kubectl_binary
# shellcheck source=./load_yaml_env.sh
source "${repo_root}/splat/scripts/load_yaml_env.sh"
if [[ -n "${BUILD_CONTEXT_CONFIG_PATH:-}" ]]; then
	load_yaml_env "$BUILD_CONTEXT_CONFIG_PATH"
fi
load_yaml_env "${repo_root}/splat/configs/build_context_archive.yaml"
load_yaml_env "${repo_root}/splat/configs/build_context.yaml"

namespace="${K8S_NAMESPACE:?set K8S_NAMESPACE}"
s3_secret_name="${S3_SECRET_NAME:?set S3_SECRET_NAME}"
s3_context_bucket="${S3_CONTEXT_BUCKET:?set S3_CONTEXT_BUCKET}"
s3_context_key="${S3_CONTEXT_KEY:?set S3_CONTEXT_KEY}"
archive_path="${ARCHIVE_PATH:?set ARCHIVE_PATH}"
configmap_name="${CONFIGMAP_NAME:-${BUILD_CONTEXT_CONFIGMAP_NAME:?set BUILD_CONTEXT_CONFIGMAP_NAME}}"
job_name="${JOB_NAME:-${BUILD_CONTEXT_JOB_NAME:?set BUILD_CONTEXT_JOB_NAME}}"
upload_mode="${BUILD_CONTEXT_UPLOAD_MODE:?set BUILD_CONTEXT_UPLOAD_MODE}"

decode_b64() {
	local value="$1"
	if [[ -z "${value}" ]]; then
		return 0
	fi
	base64 -d <<<"${value}"
}

get_s3_secret_field() {
	local key="$1"
	kubectl -n "$namespace" get secret "$s3_secret_name" -o "jsonpath={.data.${key}}" 2>/dev/null || true
}

load_s3_secret_for_local_upload() {
	if [[ -z "${AWS_ACCESS_KEY_ID:-}" ]]; then
		AWS_ACCESS_KEY_ID="$(decode_b64 "$(get_s3_secret_field AWS_ACCESS_KEY_ID)")"
		export AWS_ACCESS_KEY_ID
	fi
	if [[ -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
		AWS_SECRET_ACCESS_KEY="$(decode_b64 "$(get_s3_secret_field AWS_SECRET_ACCESS_KEY)")"
		export AWS_SECRET_ACCESS_KEY
	fi
	if [[ -z "${S3_ENDPOINT_URL:-}" ]]; then
		S3_ENDPOINT_URL="$(decode_b64 "$(get_s3_secret_field S3_ENDPOINT_URL)")"
		export S3_ENDPOINT_URL
	fi
}

upload_buildctx_with_local_aws() {
	if ! command -v aws >/dev/null 2>&1; then
		echo "Local build-context upload skipped: aws CLI is not available." >&2
		return 127
	fi

	load_s3_secret_for_local_upload
	case "${S3_ENDPOINT_URL:-}" in
		""|http://rook-*|https://rook-*|*.rook|*.rook/*)
			S3_ENDPOINT_URL="${LOCAL_S3_ENDPOINT_URL:?set LOCAL_S3_ENDPOINT_URL}"
			;;
	esac
	export S3_ENDPOINT_URL

	if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
		echo "Local build-context upload skipped: AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY are not set." >&2
		return 2
	fi

	local tmpdir aws_config_file endpoint_args=()
	tmpdir="$(mktemp -d)"
	aws_config_file="${tmpdir}/aws-config"
	trap 'rm -rf "$tmpdir"' RETURN

	{
		echo "[default]"
		echo "output = json"
		echo "s3 ="
		echo "    signature_version = s3v4"
		echo "    addressing_style = path"
		echo "    multipart_threshold = ${BUILD_CONTEXT_MULTIPART_THRESHOLD}"
		echo "    multipart_chunksize = ${BUILD_CONTEXT_MULTIPART_CHUNKSIZE}"
		if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
			echo "    endpoint_url = ${S3_ENDPOINT_URL}"
		fi
	} >"$aws_config_file"

	export AWS_CONFIG_FILE="$aws_config_file"
	export AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}"
	export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:?set AWS_DEFAULT_REGION}"

	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		endpoint_args=(--endpoint-url "$S3_ENDPOINT_URL")
	fi

	aws "${endpoint_args[@]}" s3 cp --no-progress \
		"$archive_path" \
		"s3://${s3_context_bucket}/${s3_context_key}"
}

upload_buildctx_with_k8s_job() {
	local attempt
	attempt="$("${PYTHON_BIN:-${PYTHON:-python3}}" -c 'import uuid; print(uuid.uuid4().hex)')"
	if [[ -z "${JOB_NAME:-}" && "$job_name" == "upload-buildctx" ]]; then
		job_name="${job_name}-${attempt}"
	fi
	if [[ -z "${CONFIGMAP_NAME:-}" && "$configmap_name" == "buildctx-latest" ]]; then
		configmap_name="${configmap_name}-${attempt}"
	fi
	echo "Build-context upload: job/$job_name configmap/$configmap_name" >&2
	create_immutable_file_configmap "$namespace" "$configmap_name" --from-file="${BUILD_CONTEXT_ARCHIVE_KEY}=$archive_path"

	create_rendered_k8s_manifest \
		"$repo_root/splat/k8s/jobs/upload-buildctx.job.yaml" \
		"$namespace" \
		BUILD_CONTEXT_JOB_NAME "$job_name" \
		BUILD_CONTEXT_CONFIGMAP_NAME "$configmap_name" \
		BUILD_CONTEXT_UPLOAD_IMAGE "$BUILD_CONTEXT_UPLOAD_IMAGE" \
		BUILD_CONTEXT_UPLOAD_CPU "$BUILD_CONTEXT_UPLOAD_CPU" \
		BUILD_CONTEXT_UPLOAD_MEMORY "$BUILD_CONTEXT_UPLOAD_MEMORY" \
		BUILD_CONTEXT_ARCHIVE_KEY "$BUILD_CONTEXT_ARCHIVE_KEY" \
		BUILD_CONTEXT_MOUNT_PATH "$BUILD_CONTEXT_MOUNT_PATH" \
		S3_SECRET_NAME "$s3_secret_name" \
		S3_CONTEXT_BUCKET "$s3_context_bucket" \
		S3_CONTEXT_KEY "$s3_context_key" >/dev/null
	kubectl -n "$namespace" wait --for=condition=complete --timeout="$BUILD_CONTEXT_UPLOAD_TIMEOUT" "job/$job_name" >/dev/null
	if [[ "$configmap_name" == "buildctx-latest-$attempt" ]]; then
		kubectl -n "$namespace" delete configmap "$configmap_name" --ignore-not-found --wait=false --request-timeout=10s >/dev/null ||
			printf 'Could not remove ConfigMap %s after upload.\n' "$configmap_name" >&2
	fi
	kubectl -n "$namespace" logs "job/$job_name" --tail=50
}

case "$upload_mode" in
	auto)
		if ! upload_buildctx_with_local_aws; then
			echo "Falling back to Kubernetes build-context upload Job." >&2
			upload_buildctx_with_k8s_job
		fi
		;;
	local)
		upload_buildctx_with_local_aws
		;;
	k8s)
		upload_buildctx_with_k8s_job
		;;
	*)
		echo "Unsupported BUILD_CONTEXT_UPLOAD_MODE: $upload_mode" >&2
		exit 2
		;;
esac

echo "Uploaded $archive_path to s3://$s3_context_bucket/$s3_context_key"
