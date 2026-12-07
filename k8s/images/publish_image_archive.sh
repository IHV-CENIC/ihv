#!/bin/sh

# Purpose: Publish one Docker image archive with the repository's bounded registry contract.
# Usage: Configure the IMAGE_* and REGISTRY_AUTH_FILE variables, then run this script.
# Environment:
#   IMAGE_ARCHIVE_PATH              Docker archive to publish (required).
#   DESTINATION_IMAGE               Fully qualified destination image (required).
#   REGISTRY_AUTH_FILE              Docker authentication file (required).
#   IMAGE_ARCHIVE_REFERENCE         Image reference inside the archive (defaults to destination).
#   IMAGE_PUBLISH_ATTEMPT_TIMEOUT   Timeout for one attempt as N, Ns, Nm, Nh, or Nd (default: 30m).
#   IMAGE_PUBLISH_ATTEMPTS          Number of bounded outer attempts (default: 20).
#   IMAGE_PUBLISH_RETRY_DELAY       Delay between outer attempts (default: 15s).
#   IMAGE_PUBLISH_RETRY_TIMES       Skopeo transport retries per attempt (default: 20).
#   IMAGE_PUBLISH_PARALLEL_COPIES   Concurrent layer copies (default: 1).
#   IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES
#                                    Archive size that selects resumable chunks (default: 2 GiB;
#                                    0 selects chunks for every archive).
#   IMAGE_PUBLISH_CHUNK_SIZE_BYTES  Resumable registry chunk size (default: 64 MiB).
#   IMAGE_PUBLISH_REQUEST_TIMEOUT   Curl timeout in seconds for one chunk request (default: 600).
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

require_nonnegative_integer() {
	name="$1"
	eval "value=\${${name}}"
	case "${value}" in
	'' | *[!0-9]*)
		echo "${name} must be a nonnegative integer: ${value}" >&2
		exit 2
		;;
	esac
}

# Print a duration of the form N, Ns, Nm, Nh, or Nd in seconds.
require_duration_seconds() {
	name="$1"
	eval "value=\${${name}}"
	number="${value%[smhd]}"
	case "${number}" in
	'' | 0* | *[!0-9]*)
		echo "${name} must be a positive whole N, Ns, Nm, Nh, or Nd: ${value}" >&2
		exit 2
		;;
	esac
	case "${value}" in
	*d) echo $((number * 86400)) ;;
	*h) echo $((number * 3600)) ;;
	*m) echo $((number * 60)) ;;
	*) echo "${number}" ;;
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
IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES="${IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES:-2147483648}"
IMAGE_PUBLISH_TMPDIR="${IMAGE_PUBLISH_TMPDIR:-$(dirname "${IMAGE_ARCHIVE_PATH}")/.image-publisher-tmp}"

require_positive_integer IMAGE_PUBLISH_ATTEMPTS
require_positive_integer IMAGE_PUBLISH_RETRY_TIMES
require_positive_integer IMAGE_PUBLISH_PARALLEL_COPIES
require_nonnegative_integer IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES
attempt_timeout_seconds="$(require_duration_seconds IMAGE_PUBLISH_ATTEMPT_TIMEOUT)"

mkdir -p "${IMAGE_PUBLISH_TMPDIR}"
export TMPDIR="${IMAGE_PUBLISH_TMPDIR}"

archive_source="docker-archive:${IMAGE_ARCHIVE_PATH}:${IMAGE_ARCHIVE_REFERENCE}"
archive_size="$(wc -c <"${IMAGE_ARCHIVE_PATH}" | tr -d ' ')"

if [ "${IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES}" -eq 0 ] ||
	[ "${archive_size}" -ge "${IMAGE_PUBLISH_CHUNK_THRESHOLD_BYTES}" ]; then
	directory_publisher=/usr/local/bin/publish-image-directory-chunks
	if [ ! -x "${directory_publisher}" ]; then
		echo "Missing chunked directory publisher: ${directory_publisher}" >&2
		exit 2
	fi

	image_directory="${IMAGE_PUBLISH_TMPDIR}/image-directory"
	rm -rf "${image_directory}"
	mkdir -p "${image_directory}"
	timeout --signal=TERM --kill-after=30s "${IMAGE_PUBLISH_ATTEMPT_TIMEOUT}" \
		skopeo copy \
		--dest-compress \
		--dest-compress-format=gzip \
		--dest-force-compress-format \
		"${archive_source}" \
		"dir:${image_directory}"

	attempt=1
	while :; do
		status=0
		# The directory publisher starts no chunk that can end after this deadline, because the
		# registry discards a session in which a chunk breaks off.
		if IMAGE_DIRECTORY_PATH="${image_directory}" \
			IMAGE_PUBLISH_ATTEMPT_DEADLINE="$(($(date +%s) + attempt_timeout_seconds))" \
			timeout --signal=TERM --kill-after=30s "${IMAGE_PUBLISH_ATTEMPT_TIMEOUT}" \
			"${directory_publisher}"; then
			break
		else
			status=$?
		fi

		if [ "${attempt}" -ge "${IMAGE_PUBLISH_ATTEMPTS}" ]; then
			echo "Chunked image publication failed after ${attempt} bounded attempts." >&2
			exit "${status}"
		fi
		attempt=$((attempt + 1))
		echo "Retrying chunked image publication with reusable blobs (attempt ${attempt}/${IMAGE_PUBLISH_ATTEMPTS})." >&2
		sleep "${IMAGE_PUBLISH_RETRY_DELAY}"
	done

	echo "OK: image publication complete: ${DESTINATION_IMAGE}"
	exit 0
fi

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
