#!/usr/bin/env bash
# Shared manifest rendering and staged Job helpers sourced by common.sh.

# escape_sed_replacement escapes replacement text for sed ``s|||`` expressions.
# Args:
#   $1: replacement text
escape_sed_replacement() {
	printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'
}

# render_placeholder_template substitutes ``__NAME__`` placeholders in a template file.
# Args:
#   $1: template file path
#   remaining args: alternating placeholder name and replacement value
render_placeholder_template() {
	local src="$1"
	shift

	if (( $# % 2 != 0 )); then
		echo "render_placeholder_template: expected placeholder/value pairs" >&2
		return 2
	fi

	local sed_args=()
	local key value escaped_value
	while (( $# > 0 )); do
		key="$1"
		value="$2"
		shift 2
		escaped_value="$(escape_sed_replacement "$value")"
		sed_args+=(-e "s|__${key}__|${escaped_value}|g")
	done

	sed "${sed_args[@]}" "$src"
}

# render_kaniko_job_template renders one Kaniko+skopeo Job template using environment-provided
# block replacements for the optional Git/S3/image-tar sections.
# Args:
#   $1: template file path
#   $2: job name
#   $3: destination image
#   $4: dockerfile path relative to the selected Kaniko context
render_kaniko_job_template() {
	local template_path="$1"
	local job_name="$2"
	local destination_image="$3"
	local dockerfile="$4"

	python3 - "${template_path}" "${job_name}" "${destination_image}" "${dockerfile}" <<'PY'
import os
import sys

path, job_name, destination_image, dockerfile = sys.argv[1:]
text = open(path, "r", encoding="utf-8").read()

repls = {
	"__JOB_NAME__": job_name,
	"__DESTINATION_IMAGE__": destination_image,
	"__CONTEXT__": os.environ.get("KANIKO_CONTEXT", ""),
	"__REGISTRY_SECRET_NAME__": os.environ.get("REGISTRY_SECRET_NAME", ""),
	"__GIT_CLONE_URL__": os.environ.get("GIT_CLONE_URL", ""),
	"__GIT_CLONE_REF__": os.environ.get("GIT_CLONE_REF", ""),
	"__S3_SECRET_NAME__": os.environ.get("S3_SECRET_NAME", ""),
	"__S3_CONTEXT_BUCKET__": os.environ.get("S3_CONTEXT_BUCKET", ""),
	"__S3_CONTEXT_KEY__": os.environ.get("S3_CONTEXT_KEY", ""),
	"__KANIKO_REGISTRY_MIRROR__": os.environ.get("KANIKO_REGISTRY_MIRROR", ""),
	"__KANIKO_IMAGE_DOWNLOAD_RETRY__": os.environ.get("KANIKO_IMAGE_DOWNLOAD_RETRY", ""),
	"__SKOPEO_IMAGE__": os.environ.get("SKOPEO_IMAGE", ""),
	"__DOCKERFILE__": dockerfile,
	"__IMAGE_TAR_PATH__": os.environ.get("IMAGE_TAR_PATH", ""),
}

for key, value in repls.items():
	text = text.replace(key, value)

text = text.replace(
	"            # __GIT_SSH_ENV_BLOCK__",
	os.environ.get("GIT_SSH_ENV_BLOCK", "").rstrip("\n"),
)
text = text.replace(
	"            # __GIT_AUTH_ENV_BLOCK__",
	os.environ.get("GIT_AUTH_ENV_BLOCK", "").rstrip("\n"),
)
text = text.replace(
	"            # __KANIKO_BUILD_ARGS_BLOCK__",
	os.environ.get("KANIKO_BUILD_ARGS_BLOCK", "").rstrip("\n"),
)
text = text.replace(
	"            # __KANIKO_OUTPUT_ARGS_BLOCK__",
	os.environ.get(
		"KANIKO_OUTPUT_ARGS_BLOCK",
		"            - --tarPath=/workspace/image.tar\n            - --no-push",
	).rstrip("\n"),
)
text = text.replace(
	"        # __PUSH_CONTAINER_BLOCK__",
	os.environ.get(
		"PUSH_CONTAINER_BLOCK",
		"""        - name: skopeo-push
          image: __SKOPEO_IMAGE__
          imagePullPolicy: IfNotPresent
          command: [\"skopeo\"]
          args:
            - copy
            - --debug
            - --dest-authfile=/kaniko/.docker/config.json
            - --retry-times=20
            - docker-archive:/workspace/image.tar:__DESTINATION_IMAGE__
            - docker://__DESTINATION_IMAGE__
          volumeMounts:
            - name: docker-config
              mountPath: /kaniko/.docker
            - name: src
              mountPath: /workspace
            - name: image-tar
              mountPath: /image-tar
          resources:
            requests:
              cpu: \"2\"
              memory: \"4Gi\"
            limits:
              cpu: \"2\"
              memory: \"4Gi\"""",
	).replace("__SKOPEO_IMAGE__", os.environ.get("SKOPEO_IMAGE", "")).rstrip("\n"),
)
text = text.replace(
	"        # __IMAGE_TAR_VOLUME_BLOCK__",
	os.environ.get("IMAGE_TAR_VOLUME_BLOCK", "").rstrip("\n"),
)
text = text.replace(
	"        # __GIT_SSH_VOLUME_BLOCK__",
	os.environ.get("GIT_SSH_VOLUME_BLOCK", "").rstrip("\n"),
)
text = text.replace(
	"            # __GIT_SSH_VOLUME_MOUNT_BLOCK__",
	os.environ.get("GIT_SSH_VOLUME_MOUNT_BLOCK", "").rstrip("\n"),
)

sys.stdout.write(text)
PY
}

# wait_for_k8s_job_completion waits for a Job via the shared helper.
# Args:
#   $1: job name
#   $2: namespace
#   $3: wait mode (required|skip)
wait_for_k8s_job_completion() {
	local job_name="$1"
	local namespace="$2"
	local wait_mode="${3:-required}"
	local wait_helper="${SPLAT_ROOT}/../scripts/wait_job.sh"

	case "$wait_mode" in
		required)
			"${wait_helper}" "$job_name" "$namespace"
			;;
		skip)
			return 0
			;;
		*)
			echo "wait_for_k8s_job_completion: unsupported wait mode '${wait_mode}'" >&2
			return 2
			;;
	esac
}

# apply_staged_k8s_manifest applies an already-rendered manifest file in one namespace.
# Args:
#   $1: rendered manifest path
#   $2: namespace
apply_staged_k8s_manifest() {
	local manifest_path="$1"
	local namespace="$2"

	# This helper assumes rendering already happened, so every caller applies the exact staged file
	# it just inspected or wrote rather than re-deriving placeholders during apply.
	kubectl -n "$namespace" apply -f "${manifest_path}"
}

# apply_rendered_k8s_manifest renders a template to a temporary manifest, applies it, and cleans up.
# Args:
#   $1: template file path
#   $2: namespace
#   remaining args: alternating placeholder name and replacement value
apply_rendered_k8s_manifest() {
	local template_path="$1"
	local namespace="$2"
	shift 2

	local tmpdir manifest_path exit_code=0
	tmpdir="$(mktemp -d)"
	manifest_path="${tmpdir}/$(basename "${template_path}")"

	if render_placeholder_template "$template_path" "$@" >"${manifest_path}"; then
		apply_staged_k8s_manifest "${manifest_path}" "$namespace" || exit_code=$?
	else
		exit_code=$?
	fi

	rm -rf "$tmpdir"
	return "$exit_code"
}

# apply_file_configmap creates or updates one ConfigMap from caller-provided file arguments.
# Args:
#   $1: namespace
#   $2: ConfigMap name
#   remaining args: `kubectl create configmap` file flags such as `--from-file=...`
apply_file_configmap() {
	local namespace="$1"
	local configmap_name="$2"
	shift 2

	kubectl -n "$namespace" create configmap "$configmap_name" "$@" \
		--dry-run=client -o yaml | kubectl -n "$namespace" apply -f - >/dev/null
}

# delete_k8s_job_if_present removes one Job if it already exists.
# Args:
#   $1: namespace
#   $2: job name
delete_k8s_job_if_present() {
	local namespace="$1"
	local job_name="$2"

	kubectl -n "$namespace" delete job "$job_name" --ignore-not-found >/dev/null
}

# run_staged_k8s_job applies an already-rendered Job manifest and optionally waits.
# Args:
#   $1: rendered manifest path
#   $2: namespace
#   $3: job name
#   $4: wait mode (required|skip)
run_staged_k8s_job() {
	local manifest_path="$1"
	local namespace="$2"
	local job_name="$3"
	local wait_mode="${4:-required}"

	# Keep apply and wait coupled here so wrapper scripts can share one path for direct submits,
	# optional waits, and render-only paths that bypass this helper entirely.
	apply_staged_k8s_manifest "${manifest_path}" "${namespace}" || return $?
	wait_for_k8s_job_completion "$job_name" "$namespace" "$wait_mode" || return $?
}

# run_rendered_k8s_job renders a template into a temporary manifest, applies it, and waits.
# Args:
#   $1: template file path
#   $2: rendered manifest file name
#   $3: namespace
#   $4: job name
#   $5: wait mode (required|skip)
#   remaining args: alternating placeholder name and replacement value
run_rendered_k8s_job() {
	local template_path="$1"
	local manifest_name="$2"
	local namespace="$3"
	local job_name="$4"
	local wait_mode="$5"
	shift 5

	local tmpdir manifest_path exit_code=0
	tmpdir="$(mktemp -d)"
	manifest_path="${tmpdir}/${manifest_name}"

	# Keep the render/apply path two-phase so callers can preserve the render failure separately
	# from apply/wait failures while still cleaning up the temporary manifest directory.
	if render_placeholder_template "$template_path" "$@" >"${manifest_path}"; then
		run_staged_k8s_job "${manifest_path}" "$namespace" "$job_name" "$wait_mode" || exit_code=$?
	else
		exit_code=$?
	fi

	rm -rf "$tmpdir"
	return "$exit_code"
}
