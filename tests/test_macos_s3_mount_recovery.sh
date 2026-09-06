#!/usr/bin/env bash

set -euo pipefail

# Purpose: Prove the macOS S3 mountpoint guard recovers a stale FUSE mount.
# Usage: ./tests/test_macos_s3_mount_recovery.sh, or through the repository test target.
# Side effects: None outside one temporary fixture directory, which the exit trap removes.
#   Fake mount, df, and umount commands stand in for the real tools.
# Exit: Non-zero when a recovery assertion fails.

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf "${fixture}"' EXIT

mkdir -p "${fixture}/bin" "${fixture}/scripts"
cp "${repo_root}/storage/macos/ensure-s3-mountpoint.sh" "${fixture}/scripts/"
cp "${repo_root}/storage/macos/s3_mount_health.sh" "${fixture}/scripts/"
touch "${fixture}/mounted"

cat >"${fixture}/bin/mount" <<EOF
#!/usr/bin/env bash
if [[ -e "${fixture}/mounted" ]]; then
    printf ':s3:test on /Volumes/ihv-s3 (macfuse)\n'
fi
EOF
cat >"${fixture}/bin/df" <<'EOF'
#!/usr/bin/env bash
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
printf ':s3:test 0 0 0 100%% /Volumes/ihv-s3\n'
EOF
cat >"${fixture}/bin/umount" <<EOF
#!/usr/bin/env bash
printf 'umount %s\n' "\$*" >>"${fixture}/actions"
rm -f "${fixture}/mounted"
EOF
cat >"${fixture}/bin/launchctl" <<EOF
#!/usr/bin/env bash
printf 'launchctl %s\n' "\$*" >>"${fixture}/actions"
EOF
cat >"${fixture}/bin/id" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == -u ]]; then
    printf '501\n'
else
    /usr/bin/id "$@"
fi
EOF
for command in rmdir mkdir chown chmod; do
    cat >"${fixture}/bin/${command}" <<EOF
#!/usr/bin/env bash
printf '${command} %s\n' "\$*" >>"${fixture}/actions"
EOF
done
chmod +x "${fixture}/bin/"*

PATH="${fixture}/bin:/usr/bin:/bin" \
    "${fixture}/scripts/ensure-s3-mountpoint.sh" /Volumes/ihv-s3 testuser staff

expected="${fixture}/expected"
cat >"${expected}" <<'EOF'
launchctl stop gui/501/com.ihv.s3-mount
umount -f /Volumes/ihv-s3
rmdir /Volumes/ihv-s3
mkdir -p /Volumes/ihv-s3
chown testuser:staff /Volumes/ihv-s3
chmod 755 /Volumes/ihv-s3
launchctl kickstart -k gui/501/com.ihv.s3-mount
EOF
diff -u "${expected}" "${fixture}/actions"

rm -f "${fixture}/actions" "${fixture}/mounted"
PATH="${fixture}/bin:/usr/bin:/bin" \
    "${fixture}/scripts/ensure-s3-mountpoint.sh" /Volumes/ihv-s3 testuser staff

cat >"${expected}" <<'EOF'
rmdir /Volumes/ihv-s3
mkdir -p /Volumes/ihv-s3
chown testuser:staff /Volumes/ihv-s3
chmod 755 /Volumes/ihv-s3
launchctl kickstart -k gui/501/com.ihv.s3-mount
EOF
diff -u "${expected}" "${fixture}/actions"

printf 'macOS S3 stale-mount recovery checks passed\n'
