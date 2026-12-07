#!/bin/sh

# Purpose: Publish a Skopeo dir-transport image through resumable registry blob chunks.
# Usage: Configure IMAGE_DIRECTORY_PATH, DESTINATION_IMAGE, and REGISTRY_AUTH_FILE, then run this
#   script after `skopeo copy --dest-compress SOURCE dir:IMAGE_DIRECTORY_PATH`.
# Environment:
#   IMAGE_DIRECTORY_PATH            Skopeo dir-transport image directory (required).
#   DESTINATION_IMAGE               Fully qualified destination image with tag (required).
#   REGISTRY_AUTH_FILE              Docker authentication file (required).
#   IMAGE_PUBLISH_CHUNK_SIZE_BYTES  Per-request blob chunk size (default: 67108864).
#   IMAGE_PUBLISH_REQUEST_TIMEOUT   Curl timeout in seconds for one registry request (default: 600).
#   IMAGE_PUBLISH_ATTEMPT_DEADLINE  Epoch second at which the caller stops this attempt (optional).
#                                   The script starts no chunk that can end after this second.
#   REGISTRY_TOKEN_REFRESH_SECONDS  Reuse one registry token for this many seconds (default: 45).
# Side effects: Uploads missing image blobs and the manifest to DESTINATION_IMAGE. Keeps the
#   upload location of each unfinished blob in IMAGE_DIRECTORY_PATH/.upload-state. The next
#   attempt on the same directory continues that blob at the offset that the registry reports.
# Exit behavior: Exits 75 when it stops before the attempt deadline. Fails for invalid inputs,
#   unsupported registry authentication, rejected chunks, digest mismatches, or an unverified
#   manifest.

set -eu

if [ "${1:-}" = "--help" ]; then
	sed -n '3,20p' "$0"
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
	# Shell arithmetic reads a number with a leading zero as octal.
	case "${value}" in
	'' | *[!0-9]* | 0*)
		echo "${name} must be a positive integer without a leading zero: ${value}" >&2
		exit 2
		;;
	esac
}

require_value IMAGE_DIRECTORY_PATH
require_value DESTINATION_IMAGE
require_value REGISTRY_AUTH_FILE

IMAGE_PUBLISH_CHUNK_SIZE_BYTES="${IMAGE_PUBLISH_CHUNK_SIZE_BYTES:-67108864}"
IMAGE_PUBLISH_REQUEST_TIMEOUT="${IMAGE_PUBLISH_REQUEST_TIMEOUT:-600}"
REGISTRY_TOKEN_REFRESH_SECONDS="${REGISTRY_TOKEN_REFRESH_SECONDS:-45}"
require_positive_integer IMAGE_PUBLISH_CHUNK_SIZE_BYTES
require_positive_integer IMAGE_PUBLISH_REQUEST_TIMEOUT
require_positive_integer REGISTRY_TOKEN_REFRESH_SECONDS
IMAGE_PUBLISH_ATTEMPT_DEADLINE="${IMAGE_PUBLISH_ATTEMPT_DEADLINE:-}"
if [ -n "${IMAGE_PUBLISH_ATTEMPT_DEADLINE}" ]; then
	require_positive_integer IMAGE_PUBLISH_ATTEMPT_DEADLINE
fi

if [ ! -d "${IMAGE_DIRECTORY_PATH}" ]; then
	echo "Image directory does not exist: ${IMAGE_DIRECTORY_PATH}" >&2
	exit 2
fi
if [ ! -f "${IMAGE_DIRECTORY_PATH}/manifest.json" ]; then
	echo "Image manifest does not exist: ${IMAGE_DIRECTORY_PATH}/manifest.json" >&2
	exit 2
fi
if [ ! -f "${REGISTRY_AUTH_FILE}" ]; then
	echo "Registry authentication file does not exist: ${REGISTRY_AUTH_FILE}" >&2
	exit 2
fi

registry_host="${DESTINATION_IMAGE%%/*}"
image_reference="${DESTINATION_IMAGE#*/}"
if [ "${registry_host}" = "${DESTINATION_IMAGE}" ]; then
	echo "DESTINATION_IMAGE must include a registry host: ${DESTINATION_IMAGE}" >&2
	exit 2
fi

case "${image_reference}" in
*@*)
	repository="${image_reference%@*}"
	reference="${image_reference#*@}"
	;;
*)
	last_component="${image_reference##*/}"
	case "${last_component}" in
	*:*)
		reference="${last_component##*:}"
		repository="${image_reference%:*}"
		;;
	*)
		repository="${image_reference}"
		reference=latest
		;;
	esac
	;;
esac

registry_url="https://${registry_host}"
work_dir="$(mktemp -d "${IMAGE_DIRECTORY_PATH}/.registry-upload.XXXXXX")"
trap 'rm -rf "${work_dir}"' EXIT
upload_state_dir="${IMAGE_DIRECTORY_PATH}/.upload-state"
mkdir -p "${upload_state_dir}"

auth_value="$(jq -r --arg host "${registry_host}" '.auths[$host].auth // empty' "${REGISTRY_AUTH_FILE}")"
if [ -n "${auth_value}" ]; then
	registry_credentials="$(printf '%s' "${auth_value}" | base64 --decode)"
else
	registry_username="$(jq -r --arg host "${registry_host}" '.auths[$host].username // empty' "${REGISTRY_AUTH_FILE}")"
	registry_password="$(jq -r --arg host "${registry_host}" '.auths[$host].password // empty' "${REGISTRY_AUTH_FILE}")"
	registry_credentials="${registry_username}:${registry_password}"
fi
if [ "${registry_credentials}" = ":" ]; then
	echo "No inline credentials found for ${registry_host}" >&2
	exit 2
fi

curl -sS --connect-timeout 20 --max-time "${IMAGE_PUBLISH_REQUEST_TIMEOUT}" \
	-D "${work_dir}/challenge.headers" -o /dev/null "${registry_url}/v2/" || true
auth_challenge="$(
	tr -d '\r' <"${work_dir}/challenge.headers" |
		sed -n 's/^[Ww][Ww][Ww]-[Aa]uthenticate: *[Bb]earer //p' |
		tail -n 1
)"
auth_realm="$(printf '%s' "${auth_challenge}" | sed -n 's/.*realm="\([^"]*\)".*/\1/p')"
auth_service="$(printf '%s' "${auth_challenge}" | sed -n 's/.*service="\([^"]*\)".*/\1/p')"
if [ -z "${auth_realm}" ] || [ -z "${auth_service}" ]; then
	echo "Registry did not provide a supported Bearer authentication challenge" >&2
	exit 2
fi

get_registry_token() {
	curl -fsS --connect-timeout 20 --max-time "${IMAGE_PUBLISH_REQUEST_TIMEOUT}" \
		--retry 5 --retry-all-errors --retry-delay 2 --get -u "${registry_credentials}" \
		--data-urlencode "service=${auth_service}" \
		--data-urlencode "scope=repository:${repository}:pull,push" \
		"${auth_realm}" |
		jq -er '.token // .access_token'
}

registry_token=
registry_token_obtained_at=0

ensure_registry_token() {
	now="$(date +%s)"
	token_age=$((now - registry_token_obtained_at))
	if [ -n "${registry_token}" ] && [ "${token_age}" -lt "${REGISTRY_TOKEN_REFRESH_SECONDS}" ]; then
		return 0
	fi
	registry_token="$(get_registry_token)"
	registry_token_obtained_at="${now}"
}

absolute_upload_location() {
	case "$1" in
	http://* | https://*) printf '%s' "$1" ;;
	/*) printf '%s%s' "${registry_url}" "$1" ;;
	*)
		echo "Registry returned an invalid upload location" >&2
		return 1
		;;
	esac
}

response_location() {
	tr -d '\r' <"${work_dir}/response.headers" |
		sed -n 's/^[Ll]ocation: *//p' |
		tail -n 1
}

# Print the last byte offset of a registry `Range: 0-<last>` header.
response_range_end() {
	tr -d '\r' <"${work_dir}/response.headers" |
		sed -n 's/^[Rr]ange: *\(bytes=\)\{0,1\}0-\([0-9][0-9]*\)$/\2/p' |
		tail -n 1
}

# Write the upload location in one rename, so a stopped attempt never leaves a partial line.
save_upload_location() {
	printf '%s\n' "$2" >"$1.tmp"
	mv "$1.tmp" "$1"
}

# Succeed when a status shows that the registry refused the upload session itself. After a
# transport, authentication, rate, or server failure, a later attempt checks the session again.
registry_refused() {
	case "$1" in
	401 | 429) return 1 ;;
	4??) return 0 ;;
	esac
	return 1
}

request_code() {
	curl -sS --connect-timeout 20 --max-time "${IMAGE_PUBLISH_REQUEST_TIMEOUT}" \
		-D "${work_dir}/response.headers" -o "${work_dir}/response.body" \
		-w '%{http_code}' "$@"
}

find_blob_file() {
	digest_hex="${1#sha256:}"
	for candidate in \
		"${IMAGE_DIRECTORY_PATH}/${digest_hex}" \
		"${IMAGE_DIRECTORY_PATH}/${digest_hex}.tar" \
		"${IMAGE_DIRECTORY_PATH}/$1"; do
		if [ -f "${candidate}" ]; then
			printf '%s\n' "${candidate}"
			return 0
		fi
	done
	echo "Missing dir-transport blob for $1" >&2
	return 1
}

# Continue the saved upload of the current blob at the offset that the registry reports. Leaves
# upload_location empty when a new upload must start. Fails, and keeps the saved upload, when the
# registry does not report the state of that upload. Call it as a plain command: inside an `if`
# or `||` condition, set -e does not stop the attempt at a failed step.
resume_saved_upload() {
	saved_location="$(cat "${state_file}")"
	case "${saved_location}" in
	"${registry_url}/v2/${repository}/blobs/uploads/"*) ;;
	*)
		echo "Saved upload of ${digest} is for another destination." \
			"The script starts a new upload." >&2
		rm -f "${state_file}"
		return 0
		;;
	esac
	ensure_registry_token
	code="$(request_code -H "Authorization: Bearer ${registry_token}" "${saved_location}")" || true
	if [ "${code}" = 204 ]; then
		range_end="$(response_range_end)"
		# A range of 0-0 can mean zero bytes or one byte, so only a longer range resumes.
		if [ -n "${range_end}" ] && [ "${range_end}" -gt 0 ] &&
			[ "${range_end}" -lt "${blob_size}" ]; then
			offset=$((range_end + 1))
			resumed_location="$(response_location)"
			upload_location="$(absolute_upload_location "${resumed_location:-${saved_location}}")"
			echo "Resuming registry blob: ${digest} ${offset}/${blob_size}"
			return 0
		fi
	elif ! registry_refused "${code}"; then
		echo "State of the saved upload of ${digest} is unknown (HTTP ${code})." \
			"The next attempt checks it again." >&2
		return 1
	fi
	echo "Saved upload of ${digest} cannot resume (HTTP ${code})." \
		"The script starts a new upload." >&2
	rm -f "${state_file}"
}

publish_blob() {
	digest="$1"
	state_file="${upload_state_dir}/${digest#sha256:}"
	blob_path="$(find_blob_file "${digest}")"
	actual_digest="sha256:$(sha256sum "${blob_path}" | cut -d' ' -f1)"
	if [ "${actual_digest}" != "${digest}" ]; then
		echo "Blob digest mismatch: expected ${digest}, got ${actual_digest}" >&2
		return 1
	fi

	ensure_registry_token
	code=
	if ! code="$(request_code -I -H "Authorization: Bearer ${registry_token}" \
		"${registry_url}/v2/${repository}/blobs/${digest}")"; then
		echo "Blob existence check was inconclusive for ${digest}; attempting a resumable upload." >&2
	fi
	# GitLab's registry redirects existing blob reads to object storage. The authenticated 307 is
	# therefore the positive existence response for that backend, while other registries may serve
	# the blob directly with 200.
	if [ "${code}" = 200 ] || [ "${code}" = 307 ]; then
		rm -f "${state_file}"
		echo "Reusing registry blob: ${digest}"
		return 0
	fi
	if [ -n "${code}" ] && [ "${code}" != 404 ]; then
		echo "Blob existence check failed for ${digest}: HTTP ${code}" >&2
		cat "${work_dir}/response.body" >&2
		return 1
	fi

	blob_size="$(wc -c <"${blob_path}" | tr -d ' ')"
	offset=0
	upload_location=
	if [ -f "${state_file}" ]; then
		resume_saved_upload
	fi

	if [ -z "${upload_location}" ]; then
		ensure_registry_token
		code="$(request_code -X POST -H "Authorization: Bearer ${registry_token}" \
			-H 'Content-Length: 0' "${registry_url}/v2/${repository}/blobs/uploads/")"
		if [ "${code}" != 202 ]; then
			echo "Blob upload start failed for ${digest}: HTTP ${code}" >&2
			cat "${work_dir}/response.body" >&2
			return 1
		fi
		upload_location="$(absolute_upload_location "$(response_location)")"
		save_upload_location "${state_file}" "${upload_location}"
	fi

	while [ "${offset}" -lt "${blob_size}" ]; do
		count="${IMAGE_PUBLISH_CHUNK_SIZE_BYTES}"
		remaining=$((blob_size - offset))
		if [ "${remaining}" -lt "${count}" ]; then
			count="${remaining}"
		fi
		end=$((offset + count - 1))
		ensure_registry_token
		# A chunk that breaks off makes the registry discard the session data. Thus start a chunk
		# only when its request timeout ends before the attempt deadline. The check follows the
		# token refresh, so the PATCH starts at once after it.
		latest_chunk_end=$(($(date +%s) + IMAGE_PUBLISH_REQUEST_TIMEOUT))
		if [ -n "${IMAGE_PUBLISH_ATTEMPT_DEADLINE}" ] &&
			[ "${latest_chunk_end}" -gt "${IMAGE_PUBLISH_ATTEMPT_DEADLINE}" ]; then
			echo "Stopping at ${digest} ${offset}/${blob_size}, before the attempt deadline." \
				"The next attempt continues from this offset." >&2
			return 75
		fi
		code="$(
			dd if="${blob_path}" iflag=skip_bytes,count_bytes skip="${offset}" count="${count}" status=none |
				request_code --connect-timeout 20 --max-time "${IMAGE_PUBLISH_REQUEST_TIMEOUT}" \
					-X PATCH -H "Authorization: Bearer ${registry_token}" -H 'Expect:' \
					-H 'Content-Type: application/octet-stream' \
					-H "Content-Length: ${count}" -H "Content-Range: ${offset}-${end}" \
					--data-binary @- "${upload_location}"
		)"
		if [ "${code}" != 202 ]; then
			echo "Blob chunk failed for ${digest} at ${offset}-${end}: HTTP ${code}" >&2
			cat "${work_dir}/response.body" >&2
			# After any other failure, the next attempt asks the registry for the stored offset.
			if registry_refused "${code}"; then
				rm -f "${state_file}"
			fi
			return 1
		fi
		upload_location="$(absolute_upload_location "$(response_location)")"
		save_upload_location "${state_file}" "${upload_location}"
		offset=$((end + 1))
		echo "Uploaded blob chunk: ${digest} ${offset}/${blob_size}"
	done

	case "${upload_location}" in
	*\?*) query_separator='&' ;;
	*) query_separator='?' ;;
	esac
	ensure_registry_token
	code="$(request_code -X PUT -H "Authorization: Bearer ${registry_token}" \
		-H 'Content-Length: 0' \
		"${upload_location}${query_separator}digest=${digest}")"
	# The registry ends the session on this request, so the next attempt must not resume it.
	rm -f "${state_file}"
	if [ "${code}" != 201 ]; then
		echo "Blob upload finalization failed for ${digest}: HTTP ${code}" >&2
		cat "${work_dir}/response.body" >&2
		return 1
	fi
	echo "Published registry blob: ${digest}"
}

jq -r '.config.digest, .layers[].digest' "${IMAGE_DIRECTORY_PATH}/manifest.json" |
	sort -u >"${work_dir}/blob-digests"
while IFS= read -r digest; do
	publish_blob "${digest}"
done <"${work_dir}/blob-digests"

manifest_media_type="$(
	jq -r '.mediaType // "application/vnd.docker.distribution.manifest.v2+json"' \
		"${IMAGE_DIRECTORY_PATH}/manifest.json"
)"
ensure_registry_token
code="$(request_code -X PUT -H "Authorization: Bearer ${registry_token}" \
	-H "Content-Type: ${manifest_media_type}" \
	--data-binary "@${IMAGE_DIRECTORY_PATH}/manifest.json" \
	"${registry_url}/v2/${repository}/manifests/${reference}")"
if [ "${code}" != 201 ]; then
	echo "Manifest publication failed: HTTP ${code}" >&2
	cat "${work_dir}/response.body" >&2
	exit 1
fi

ensure_registry_token
code="$(request_code -I -H "Authorization: Bearer ${registry_token}" \
	-H "Accept: ${manifest_media_type}" \
	"${registry_url}/v2/${repository}/manifests/${reference}")"
if [ "${code}" != 200 ]; then
	echo "Manifest verification failed: HTTP ${code}" >&2
	exit 1
fi

echo "OK: chunked image directory publication complete: ${DESTINATION_IMAGE}"
