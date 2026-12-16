#!/bin/sh
set -eu

# Purpose: Install the pinned, checksum-verified rclone release for the current Linux
#   architecture.
# Usage: sh dev/install/install_rclone.sh
# Pin: rclone_version and the two SHA-256 lines below are the one rclone pin of the sorter image.
# Side effects: Installs the rclone binary under /usr/local/bin, then removes build files.
# Exit behavior: Exits 2 when given arguments, because this file holds the pin. Fails for
#   unsupported architectures or download, checksum, and version errors.

rclone_version=1.75.0
rclone_amd64_sha256=aa2804e08f48250e71009c727124b6341cd0288465804a9a09d14663cabafbaa
rclone_arm64_sha256=d0ad88ba4c8e285b7c9efa591e0ab643280a91741e13c27f3a9c0957ccfa5203

if [ "$#" -ne 0 ]; then
    echo "install_rclone.sh takes no arguments. Its pin is in the file." >&2
    exit 2
fi

case "$(uname -m)" in
    x86_64)
        archive_arch=amd64
        expected_sha256="${rclone_amd64_sha256}"
        ;;
    aarch64 | arm64)
        archive_arch=arm64
        expected_sha256="${rclone_arm64_sha256}"
        ;;
    *)
        echo "Unsupported rclone architecture: $(uname -m)" >&2
        exit 1
        ;;
esac

archive_name="rclone-v${rclone_version}-linux-${archive_arch}.zip"
archive_path="/tmp/${archive_name}"
source_path=/tmp/ihv-rclone-source

rm -rf "${source_path}"
mkdir -p "${source_path}"
curl --fail --silent --show-error --location \
    "https://downloads.rclone.org/v${rclone_version}/${archive_name}" \
    --output "${archive_path}"
printf '%s  %s\n' "${expected_sha256}" "${archive_path}" | sha256sum --check --strict
unzip -q "${archive_path}" -d "${source_path}"
install -m 0755 "${source_path}/${archive_name%.zip}/rclone" /usr/local/bin/rclone
test "$(rclone version | head -n 1)" = "rclone v${rclone_version}"

rm -rf "${source_path}"
rm -f "${archive_path}"
