#!/bin/sh

# Purpose: Publish one Docker image archive with the repository's bounded registry contract.
# Usage: Configure the IMAGE_* and REGISTRY_AUTH_FILE variables, then run this script.
# Environment:
#   IMAGE_ARCHIVE_PATH              Docker archive to publish (required).
#   DESTINATION_IMAGE               Fully qualified destination image (required).
#   REGISTRY_AUTH_FILE              Docker authentication file (required).
#   IMAGE_ARCHIVE_REFERENCE         Image reference inside the archive (defaults to destination).
#   IMAGE_PUBLISH_ATTEMPT_TIMEOUT   Timeout for one Skopeo attempt (default: 30m).
#   IMAGE_PUBLISH_ATTEMPTS          Number of bounded outer attempts (default: 20).
#   IMAGE_PUBLISH_RETRY_DELAY       Delay between outer attempts (default: 15s).
#   IMAGE_PUBLISH_RETRY_TIMES       Skopeo transport retries per attempt (default: 20).
#   IMAGE_PUBLISH_PARALLEL_COPIES   Concurrent layer copies (default: 1).
#   IMAGE_PUBLISH_TMPDIR            Temporary directory (defaults beside the archive).
# Side effects: Uploads image blobs and a manifest to DESTINATION_IMAGE.
# Exit behavior: Fails when inputs are invalid or every bounded publication attempt fails.

set -eu

if [ "${1:-}" = "--help" ]; then
	sed -n '3,18p' "$0"
	exit 0
fi

require_value() {
	name="$1"
	eval "value=\${${name}:-}"
	if [ -z "${value}" ]; then
		echo "Missing required environment variable: ${name}" >&2
		exit 2
	fi
}

require_positive_integer() {
	name="$1"
	eval "value=\${${name}}"
	case "${value}" in
	'' | *[!0-9]* | 0)
		echo "${name} must be a positive integer: ${value}" >&2
		exit 2
		;;
	esac
}

require_value IMAGE_ARCHIVE_PATH
require_value DESTINATION_IMAGE
require_value REGISTRY_AUTH_FILE

if [ ! -f "${IMAGE_ARCHIVE_PATH}" ]; then
	echo "Image archive does not exist: ${IMAGE_ARCHIVE_PATH}" >&2
	exit 2
fi
if [ ! -f "${REGISTRY_AUTH_FILE}" ]; then
	echo "Registry authentication file does not exist: ${REGISTRY_AUTH_FILE}" >&2
	exit 2
fi

IMAGE_ARCHIVE_REFERENCE="${IMAGE_ARCHIVE_REFERENCE:-${DESTINATION_IMAGE}}"
IMAGE_PUBLISH_ATTEMPT_TIMEOUT="${IMAGE_PUBLISH_ATTEMPT_TIMEOUT:-30m}"
IMAGE_PUBLISH_ATTEMPTS="${IMAGE_PUBLISH_ATTEMPTS:-20}"
IMAGE_PUBLISH_RETRY_DELAY="${IMAGE_PUBLISH_RETRY_DELAY:-15s}"
IMAGE_PUBLISH_RETRY_TIMES="${IMAGE_PUBLISH_RETRY_TIMES:-20}"
IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES:-1}"
IMAGE_PUBLISH_TMPDIR="${IMAGE_PUBLISH_TMPDIR:-$(dirname "${IMAGE_ARCHIVE_PATH}")/.image-publisher-tmp}"

require_positive_integer IMAGE_PUBLISH_ATTEMPTS
require_positive_integer IMAGE_PUBLISH_RETRY_TIMES
require_positive_integer IMAGE_PUBLISH_PARALLEL_COPIES

mkdir -p "${IMAGE_PUBLISH_TMPDIR}"
export TMPDIR="${IMAGE_PUBLISH_TMPDIR}"

archive_source="docker-archive:${IMAGE_ARCHIVE_PATH}:${IMAGE_ARCHIVE_REFERENCE}"
attempt=1
while :; do
	status=0
	if timeout --signal=TERM --kill-after=30s "${IMAGE_PUBLISH_ATTEMPT_TIMEOUT}" \
		skopeo copy \
		--debug \
		--dest-authfile="${REGISTRY_AUTH_FILE}" \
		--dest-precompute-digests \
		--image-parallel-copies="${IMAGE_PUBLISH_PARALLEL_COPIES}" \
		--retry-times="${IMAGE_PUBLISH_RETRY_TIMES}" \
		--retry-delay=5s \
		"${archive_source}" \
		"docker://${DESTINATION_IMAGE}"; then
		break
	else
		status=$?
	fi

	if [ "${attempt}" -ge "${IMAGE_PUBLISH_ATTEMPTS}" ]; then
		echo "Image publication failed after ${attempt} bounded attempts." >&2
		exit "${status}"
	fi
	attempt=$((attempt + 1))
	echo "Retrying image publication with reusable digests (attempt ${attempt}/${IMAGE_PUBLISH_ATTEMPTS})." >&2
	sleep "${IMAGE_PUBLISH_RETRY_DELAY}"
done

echo "OK: image publication complete: ${DESTINATION_IMAGE}"
