# ruff: noqa: E501
# The embedded restore script keeps the shell lines exactly as they ran.
"""Render the qualification Jobs from the receiver Deployment's environment and volumes.

Usage:
  python3 render.py IMAGE backup NAME
  python3 render.py IMAGE restore NAME [RECOVERY_TARGET_NAME] [BACKUP]

The backup Job runs a remote ``wal-g backup-push``. The restore Job fetches a base backup into
an emptyDir, replays WAL with ``wal-g wal-fetch`` to the named restore point (or to the end of
the archive), promotes, and prints the rows of ``qual_marker``.
"""

from __future__ import annotations

import copy
from pathlib import Path
import sys

import yaml

HERE = Path(__file__).resolve().parent

RESTORE_SCRIPT = r"""
set -euo pipefail
data=/restore/pgdata
mkdir -p "$data"
chmod 0700 "$data"
wal-g backup-fetch "$data" "${BACKUP_NAME}"
# The base backup holds the CloudNativePG configuration, which names files that exist only in
# the cluster Pods. Keep it aside and start with a minimal recovery configuration.
for f in postgresql.conf postgresql.auto.conf pg_hba.conf pg_ident.conf custom.conf override.conf; do
  if [[ -e "$data/$f" ]]; then mv "$data/$f" "$data/$f.cnpg"; fi
done
rm -f "$data/standby.signal" "$data/postmaster.pid"
touch "$data/recovery.signal" "$data/postgresql.auto.conf"
cat > "$data/pg_hba.conf" <<'HBA'
local all all trust
HBA
cat > "$data/postgresql.conf" <<CONF
listen_addresses = ''
unix_socket_directories = '/tmp'
max_connections = 50
shared_buffers = 128MB
archive_mode = off
hot_standby = off
restore_command = 'wal-g wal-fetch %f %p'
recovery_target_timeline = 'latest'
recovery_target_action = 'promote'
CONF
if [[ -n "${RECOVERY_TARGET_NAME:-}" ]]; then
  printf "recovery_target_name = '%s'\n" "$RECOVERY_TARGET_NAME" >> "$data/postgresql.conf"
fi
pg_ctl -D "$data" -l /restore/postgres.log -w -t 600 start || { tail -80 /restore/postgres.log; exit 1; }
for attempt in $(seq 1 120); do
  if [[ "$(psql -h /tmp -U postgres -d postgres -XAtc 'SELECT pg_is_in_recovery()' 2>/dev/null)" == f ]]; then break; fi
  sleep 2
done
test "$(psql -h /tmp -U postgres -d postgres -XAtc 'SELECT pg_is_in_recovery()')" = f
echo "timeline: $(psql -h /tmp -U postgres -d postgres -XAtc 'SELECT timeline_id FROM pg_control_checkpoint()')"
echo "rows:"
psql -h /tmp -U postgres -d qual -XAtc "SELECT id || ' ' || stage FROM qual_marker ORDER BY id"
grep -E 'recovery stopping|consistent recovery state|archive recovery complete|selected new timeline|redo done' /restore/postgres.log || true
pg_ctl -D "$data" -m fast stop
"""


def _receiver() -> dict:
    return yaml.safe_load((HERE / "receiver.yaml").read_text(encoding="utf-8"))


def _job(
    image: str,
    name: str,
    command: list[str],
    extra_env: list[dict],
    volumes_extra: list[dict],
    mounts_extra: list[dict],
) -> dict:
    deployment = _receiver()
    pod = copy.deepcopy(deployment["spec"]["template"]["spec"])
    container = pod["containers"][0]
    container["name"] = "walg"
    container["image"] = image
    container["command"] = command
    container.pop("livenessProbe", None)
    container["env"] = container["env"] + extra_env
    container["volumeMounts"] = container["volumeMounts"] + mounts_extra
    container["resources"] = {
        "requests": {"cpu": "500m", "memory": "512Mi"},
        "limits": {"cpu": "600m", "memory": "600Mi"},
    }
    pod["volumes"] = pod["volumes"] + volumes_extra
    pod["restartPolicy"] = "Never"
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": "ihv-cenic",
            "labels": {
                "app.kubernetes.io/name": "walg-qualification",
                "app.kubernetes.io/component": "job",
            },
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 1800,
            "ttlSecondsAfterFinished": 86400,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "walg-qualification"}},
                "spec": pod,
            },
        },
    }


def main() -> None:
    image, kind, name = sys.argv[1:4]
    if kind == "backup":
        job = _job(image, name, ["wal-g", "backup-push"], [], [], [])
    elif kind == "restore":
        target = sys.argv[4] if len(sys.argv) > 4 else ""
        backup = sys.argv[5] if len(sys.argv) > 5 else "LATEST"
        env = [
            {"name": "RECOVERY_TARGET_NAME", "value": target},
            {"name": "BACKUP_NAME", "value": backup},
        ]
        volumes = [{"name": "restore", "emptyDir": {"sizeLimit": "4Gi"}}]
        mounts = [{"name": "restore", "mountPath": "/restore"}]
        job = _job(image, name, ["/bin/bash", "-c", RESTORE_SCRIPT], env, volumes, mounts)
    else:
        raise SystemExit(f"unknown kind {kind}")
    sys.stdout.write(yaml.safe_dump(job, sort_keys=False))


if __name__ == "__main__":
    main()
