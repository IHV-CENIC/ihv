#!/bin/sh
set -eu

# Purpose: Install one checksum-verified AWS CLI v2 release for the current Linux architecture.
# Usage: sh dev/install/install_aws_cli.sh VERSION X86_64_SHA256 AARCH64_SHA256
# Inputs: VERSION selects the upstream archive; the matching architecture checksum verifies it.
# Side effects: Installs AWS CLI v2 under /usr/local, then removes download and build files.
# Exit behavior: Fails for unsupported architectures or download, checksum, and install errors.

version="${1:?AWS CLI version is required}"
x86_64_sha256="${2:?AWS CLI x86_64 SHA-256 is required}"
aarch64_sha256="${3:?AWS CLI aarch64 SHA-256 is required}"

case "$(uname -m)" in
    x86_64 | amd64)
        archive_arch=x86_64
        expected_sha256="${x86_64_sha256}"
        ;;
    aarch64 | arm64)
        archive_arch=aarch64
        expected_sha256="${aarch64_sha256}"
        ;;
    *)
        echo "Unsupported AWS CLI architecture: $(uname -m)" >&2
        exit 1
        ;;
esac

archive_path=/tmp/ihv-awscliv2.zip
checksum_path=/tmp/ihv-awscliv2.sha256
source_path=/tmp/aws

rm -rf "${source_path}"
curl --fail --silent --show-error --location \
    "https://awscli.amazonaws.com/awscli-exe-linux-${archive_arch}-${version}.zip" \
    --output "${archive_path}"
printf '%s  %s\n' "${expected_sha256}" "${archive_path}" >"${checksum_path}"
sha256sum --check --strict "${checksum_path}"
unzip -q "${archive_path}" -d /tmp
"${source_path}/install"
aws --version

rm -rf "${source_path}"
rm -f "${archive_path}" "${checksum_path}"
