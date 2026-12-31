#!/usr/bin/env bash

set -euo pipefail

# Purpose: Prove recovery for existing and missing mountpoint directories.
# Usage: ./tests/storage/macos/test_macos_s3_mount_recovery.sh, or through the repository test target.
# Side effects: None outside one temporary fixture directory, which the exit trap removes.
#   Fake mount, df, and umount commands stand in for the real tools.
# Exit: Non-zero when a recovery assertion fails.

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
mkdir -p "${repo_root}/tmp"
fixture="$(mktemp -d "${repo_root}/tmp/macos-s3-recovery.XXXXXX")"
mount_point="${fixture}/mount point"
export TMPDIR="${fixture}"
trap 'rm -rf "${fixture}"' EXIT

mkdir -p "${fixture}/bin" "${fixture}/scripts"
cp "${repo_root}/storage/macos/ensure-s3-mountpoint.sh" "${fixture}/scripts/"
cp "${repo_root}/storage/macos/s3_mount_health.sh" "${fixture}/scripts/"

cat >"${fixture}/bin/mount" <<EOF
#!/usr/bin/env bash
if [[ -e "${fixture}/mounted" ]]; then
    printf ':s3:test on %s (macfuse)\n' "${mount_point}"
fi
EOF
cat >"${fixture}/bin/df" <<EOF
#!/usr/bin/env bash
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
printf ':s3:test 0 0 0 100%% %s\n' "${mount_point}"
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
# The recovery waits 2 s for launchd and polls each second. The fakes act at once, so each wait
# lasts 0.05 s, which still lets the fake df end inside the health probe's poll.
cat >"${fixture}/bin/sleep" <<'EOF'
#!/usr/bin/env bash
exec /bin/sleep 0.05
EOF
for command in rmdir mkdir chown chmod; do
    cat >"${fixture}/bin/${command}" <<EOF
#!/usr/bin/env bash
printf '${command} %s\n' "\$*" >>"${fixture}/actions"
EOF
    if [[ "${command}" == rmdir || "${command}" == mkdir ]]; then
        printf '/bin/%s "$@"\n' "${command}" >>"${fixture}/bin/${command}"
    fi
done
chmod +x "${fixture}/bin/"*

# Exercise the recovery workflow directly so fixtures never need a /Volumes path.
for mount_state in mounted unmounted; do
    for directory_state in existing missing; do
        rm -f "${fixture}/actions" "${fixture}/mounted"
        if [[ "${mount_state}" == mounted ]]; then
            touch "${fixture}/mounted"
        fi
        if [[ "${directory_state}" == existing ]]; then
            mkdir -p "${mount_point}"
        else
            rmdir "${mount_point}"
        fi

        PATH="${fixture}/bin:/usr/bin:/bin" bash -c '
            source "$1"
            recover_mountpoint "$2" testuser staff
        ' bash "${fixture}/scripts/ensure-s3-mountpoint.sh" "${mount_point}"

        expected="${fixture}/expected"
        : >"${expected}"
        if [[ "${mount_state}" == mounted ]]; then
            cat >>"${expected}" <<EOF
launchctl stop gui/501/com.ihv.s3-mount
umount -f ${mount_point}
EOF
        fi
        if [[ "${directory_state}" == existing ]]; then
            printf 'rmdir %s\n' "${mount_point}" >>"${expected}"
        fi
        cat >>"${expected}" <<EOF
mkdir -p ${mount_point}
chown testuser:staff ${mount_point}
chmod 755 ${mount_point}
launchctl kickstart -k gui/501/com.ihv.s3-mount
EOF
        diff -u "${expected}" "${fixture}/actions"
        [[ -d "${mount_point}" ]]
    done
done

# The executable must still reject temporary and nested paths before any commands run.
rm -f "${fixture}/actions"
for invalid_path in "${mount_point}" /Volumes /Volumes/ /Volumes/ihv-s3/nested; do
    status=0
    PATH="${fixture}/bin:/usr/bin:/bin" \
        "${fixture}/scripts/ensure-s3-mountpoint.sh" "${invalid_path}" testuser staff \
        >"${fixture}/invalid-output" 2>&1 || status=$?
    [[ "${status}" -eq 2 ]]
    grep -qF 'Refusing to manage non-standard S3 mountpoint:' "${fixture}/invalid-output"
    [[ ! -e "${fixture}/actions" ]]
done

# A valid CLI path reaches recovery with all arguments, without touching /Volumes.
bash -c '
    source "$1"
    recover_mountpoint() {
        [[ "$#" -eq 3 && "$1" == /Volumes/ihv-s3 && "$2" == testuser && "$3" == staff ]]
        printf "recovery called\n"
    }
    main /Volumes/ihv-s3 testuser staff
' bash "${fixture}/scripts/ensure-s3-mountpoint.sh" >"${fixture}/valid-output"
grep -qxF 'recovery called' "${fixture}/valid-output"

printf 'macOS S3 stale-mount recovery checks passed\n'
