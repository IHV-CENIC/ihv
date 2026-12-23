"""Write the Job that archives approved West scratch folders to S3 and then removes them.

Usage: python3 scratch_archive_job.py OUT.yaml

On December 22 we approved two sets on claim map-direct-odm-scratch-west-v1: the five trial
folders that we published on December 21 and 22, and the 50 folders with no change after
November 22 (scratch-archive-candidates.txt). For each folder, in the order below, the Job:

1. Skips it when it is not a plain folder, or when its CephFS recursive change time is after
   the listing at 16:25 PT on December 22.
2. Copies every file to s3://ihv-cenic/_backups/odm-scratch-west-1222/<folder>/ (rclone copy,
   copy-only, symlinks kept as .rclonelink files).
3. Checks that each local file has an archive object of the same name and size, and that the
   archive holds at least as many objects as the folder holds files.
4. Keeps the folder when its change time moved during the copy. Otherwise it removes it.

Each folder ends with one RESULT line of JSON. A folder that fails a step stays in place.
"""

import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-s3-mirror@sha256:"
    "b2f66400376d026fb5544bf45b23cf35384596d108228fda0da285eae204f864"
)
LISTED = datetime(2026, 12, 23, 0, 25, tzinfo=UTC).timestamp()
PUBLISHED = [
    "trial-big-0727-joint-pose-1221",
    "trial-cd1213-repair-pose-1221",
    "trial-cacc-0807-001-pose-1221-w",
    "trial-h2-0829-006-pose-1221-off27",
    "trial-h2-0829-005-pose-1221-off",
]
# The rerun of December 22 lost four downloads on this node, so the Job avoids it too.
AVOID = ["nautilus-it-cpu09.fullerton.edu"]

DRIVER = r"""
import json, os, re, shutil, subprocess, time

names = json.loads(os.environ["ARCHIVE_FOLDERS"])
listed = float(os.environ["LISTED_EPOCH"])
root = "west:ihv-cenic/_backups/odm-scratch-west-1222/"
plain = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
common = ["--links", "--retries", "3", "--low-level-retries", "10"]


def attr(path, name):
    return os.getxattr(path, name).decode()


def report(rec):
    print("RESULT", json.dumps(rec), flush=True)


for name in names:
    rec = {"folder": name}
    path = "/workspace/" + name
    if not plain.match(name) or os.path.islink(path) or not os.path.isdir(path):
        rec["result"] = "skipped: not a plain folder"
        report(rec)
        continue
    before = attr(path, "ceph.dir.rctime")
    rec.update(bytes=int(attr(path, "ceph.dir.rbytes")),
               files=int(attr(path, "ceph.dir.rfiles")), rctime=before)
    if float(before.split(".")[0]) > listed:
        rec["result"] = "skipped: changed after the listing"
        report(rec)
        continue
    start = time.monotonic()
    print("START", name, rec["bytes"], "bytes", rec["files"], "files", flush=True)
    copy = subprocess.run(
        ["rclone", "copy", path, root + name, "--transfers", "16", "--checkers", "32",
         "--s3-chunk-size", "32M", "--s3-upload-concurrency", "4", "--stats", "10m",
         "--stats-one-line", "--stats-log-level", "NOTICE", *common])
    if copy.returncode:
        rec["result"] = f"kept: copy failed with exit {copy.returncode}"
        report(rec)
        continue
    check = subprocess.run(
        ["rclone", "check", path, root + name, "--one-way", "--size-only",
         "--checkers", "32", *common])
    if check.returncode:
        rec["result"] = f"kept: check failed with exit {check.returncode}"
        report(rec)
        continue
    size = subprocess.run(["rclone", "size", "--json", root + name, *common],
                          capture_output=True, text=True)
    archive = json.loads(size.stdout) if size.returncode == 0 else {}
    rec["archive"] = archive
    if archive.get("count", -1) < rec["files"]:
        rec["result"] = "kept: the archive holds fewer objects than the folder holds files"
        report(rec)
        continue
    if attr(path, "ceph.dir.rctime") != before:
        rec["result"] = "kept: the folder changed during the copy"
        report(rec)
        continue
    shutil.rmtree(path)
    rec["result"] = "archived and removed"
    rec["seconds"] = round(time.monotonic() - start)
    report(rec)
st = os.statvfs("/workspace")
print("FREE_GIB", round(st.f_bavail * st.f_frsize / 2**30), flush=True)
"""


def core_services_exclusions() -> list[str]:
    """Return the core-services node exclusions of the committed regional S3 manifest."""
    text = subprocess.run(
        ["git", "-C", str(HERE), "show", "HEAD:storage/k8s/regional-s3-artifacts.yaml"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    names = []
    for line in text.split("# node-exclusions: core-services", 1)[1].splitlines()[1:]:
        match = re.match(r"\s*- (\S+)$", line)
        if not match:
            break
        names.append(match.group(1))
    if len(names) < 10:
        raise SystemExit(f"only {len(names)} excluded nodes found")
    return names


def folder_names() -> list[str]:
    """Return the approved folders: the published trials first, then the older folders."""
    older = []
    for line in (HERE / "scratch-archive-candidates.txt").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        older.append(line.split()[-1])
    if len(older) != 50 or len(set(older + PUBLISHED)) != 55:
        raise SystemExit(f"expected 50 older folders and 55 in all, got {len(older)}")
    if not all(re.match(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$", n) for n in older + PUBLISHED):
        raise SystemExit("a folder name is not plain")
    return PUBLISHED + older


def secret(key: str) -> dict:
    """Return an env value read from the s3-credentials Secret."""
    return {"valueFrom": {"secretKeyRef": {"name": "s3-credentials", "key": key}}}


def main() -> None:
    """Write the Job manifest."""
    env = [
        {"name": "ARCHIVE_FOLDERS", "value": json.dumps(folder_names())},
        {"name": "LISTED_EPOCH", "value": str(int(LISTED))},
        {"name": "HOME", "value": "/tmp"},
        {"name": "RCLONE_CONFIG", "value": "/tmp/rclone.conf"},
        {"name": "RCLONE_CONFIG_WEST_TYPE", "value": "s3"},
        {"name": "RCLONE_CONFIG_WEST_PROVIDER", "value": "Other"},
        {"name": "RCLONE_CONFIG_WEST_NO_CHECK_BUCKET", "value": "true"},
        {"name": "RCLONE_CONFIG_WEST_ACCESS_KEY_ID", **secret("AWS_ACCESS_KEY_ID")},
        {"name": "RCLONE_CONFIG_WEST_SECRET_ACCESS_KEY", **secret("AWS_SECRET_ACCESS_KEY")},
        {"name": "RCLONE_CONFIG_WEST_ENDPOINT", **secret("S3_ENDPOINT_URL")},
    ]
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": "scratch-archive-west-1222",
            "namespace": "ihv-cenic",
            "labels": {"app.kubernetes.io/name": "scratch-archive"},
        },
        "spec": {
            "backoffLimit": 2,
            "activeDeadlineSeconds": 43200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "scratch-archive"}},
                "spec": {
                    "restartPolicy": "Never",
                    "affinity": {
                        "nodeAffinity": {
                            "requiredDuringSchedulingIgnoredDuringExecution": {
                                "nodeSelectorTerms": [
                                    {
                                        "matchExpressions": [
                                            {
                                                "key": "kubernetes.io/hostname",
                                                "operator": "NotIn",
                                                "values": core_services_exclusions() + AVOID,
                                            },
                                            # West CephFS bulk reads: 4x slower elsewhere.
                                            {
                                                "key": "topology.kubernetes.io/region",
                                                "operator": "In",
                                                "values": ["us-west"],
                                            },
                                        ]
                                    }
                                ]
                            }
                        }
                    },
                    "containers": [
                        {
                            "name": "archive",
                            "image": IMAGE,
                            "command": ["/bin/sh", "-c"],
                            "args": [
                                ": > /tmp/rclone.conf && exec python3 -B - <<'DRIVER'"
                                + DRIVER
                                + "DRIVER\n"
                            ],
                            "env": env,
                            "securityContext": {
                                "runAsUser": 0,
                                "allowPrivilegeEscalation": False,
                                "capabilities": {"drop": ["ALL"]},
                            },
                            "resources": {
                                "requests": {
                                    "cpu": "4",
                                    "memory": "8Gi",
                                    "ephemeral-storage": "1Gi",
                                },
                                "limits": {
                                    "cpu": "4",
                                    "memory": "8Gi",
                                    "ephemeral-storage": "2Gi",
                                },
                            },
                            "volumeMounts": [{"name": "workspace", "mountPath": "/workspace"}],
                        }
                    ],
                    "volumes": [
                        {
                            "name": "workspace",
                            "persistentVolumeClaim": {
                                "claimName": "map-direct-odm-scratch-west-v1"
                            },
                        }
                    ],
                },
            },
        },
    }
    Path(sys.argv[1]).write_text(yaml.safe_dump(job, sort_keys=False, width=100))
    print("wrote", sys.argv[1], len(folder_names()), "folders")


if __name__ == "__main__":
    main()
