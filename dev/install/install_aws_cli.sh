#!/bin/sh
set -eu

# Purpose: Install the pinned, checksum-verified AWS CLI v2 release for the current Linux
#   architecture.
# Usage: sh dev/install/install_aws_cli.sh
# Pin: aws_cli_version and the two SHA-256 lines below are the one AWS CLI pin of the Dagster,
#   sorter, and COLMAP runner images. The Splat trainer repeats them, because its build context
#   cannot reach this file, and a contract test keeps its copy equal.
# Side effects: Installs or replaces AWS CLI v2 under /usr/local, then removes download and build
#   files.
# Exit behavior: Exits 2 when given arguments, because this file holds the pin. Fails for
#   unsupported architectures or download, checksum, and install errors.

aws_cli_version=2.36.25
aws_cli_x86_64_sha256=7c09cb85649d9fafef78993df08cd0672c8615c97f9b9f657c229fa5445f35c8
aws_cli_aarch64_sha256=f2eb71f9a9412d51670cd7f2f383691262c5c5f0646be60369499e6a9aaa7168

if [ "$#" -ne 0 ]; then
    echo "install_aws_cli.sh takes no arguments. Its pin is in the file." >&2
    exit 2
fi

case "$(uname -m)" in
    x86_64 | amd64)
        archive_arch=x86_64
        expected_sha256="${aws_cli_x86_64_sha256}"
        ;;
    aarch64 | arm64)
        archive_arch=aarch64
        expected_sha256="${aws_cli_aarch64_sha256}"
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
    "https://awscli.amazonaws.com/awscli-exe-linux-${archive_arch}-${aws_cli_version}.zip" \
    --output "${archive_path}"
printf '%s  %s\n' "${expected_sha256}" "${archive_path}" >"${checksum_path}"
sha256sum --check --strict "${checksum_path}"
unzip -q "${archive_path}" -d /tmp
"${source_path}/install" --update
aws --version

rm -rf "${source_path}"
rm -f "${archive_path}" "${checksum_path}"
