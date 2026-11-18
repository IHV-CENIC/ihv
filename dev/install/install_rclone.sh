#!/bin/sh
set -eu

# Purpose: Install one checksum-verified rclone release for the current Linux architecture.
# Usage: sh dev/install/install_rclone.sh VERSION AMD64_SHA256 ARM64_SHA256
# Inputs: VERSION selects the upstream archive; the matching architecture checksum verifies it.
# Side effects: Installs the rclone binary under /usr/local/bin, then removes build files.
# Exit behavior: Fails for unsupported architectures or download, checksum, and version errors.

version="${1:?rclone version is required}"
amd64_sha256="${2:?rclone amd64 SHA-256 is required}"
arm64_sha256="${3:?rclone arm64 SHA-256 is required}"

case "$(uname -m)" in
    x86_64)
        archive_arch=amd64
        expected_sha256="${amd64_sha256}"
        ;;
    aarch64 | arm64)
        archive_arch=arm64
        expected_sha256="${arm64_sha256}"
        ;;
    *)
        echo "Unsupported rclone architecture: $(uname -m)" >&2
        exit 1
        ;;
esac

archive_name="rclone-v${version}-linux-${archive_arch}.zip"
archive_path="/tmp/${archive_name}"
source_path=/tmp/ihv-rclone-source

rm -rf "${source_path}"
mkdir -p "${source_path}"
curl --fail --silent --show-error --location \
    "https://downloads.rclone.org/v${version}/${archive_name}" \
    --output "${archive_path}"
printf '%s  %s\n' "${expected_sha256}" "${archive_path}" | sha256sum --check --strict
unzip -q "${archive_path}" -d "${source_path}"
install -m 0755 "${source_path}/${archive_name%.zip}/rclone" /usr/local/bin/rclone
test "$(rclone version | head -n 1)" = "rclone v${version}"

rm -rf "${source_path}"
rm -f "${archive_path}"
