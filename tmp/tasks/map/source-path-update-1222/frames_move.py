"""Write the Job that moves the generated clip files of one Big-3 capture to IHV/EXPERIMENTS.

Usage: python3 frames_move.py MODE OUT.yaml

On December 22 we chose to move the four generated items of
IHV/SORTED/UGCS/Big-3/2026-05-25/m3m/DJI_202605251334_004/ (the clip frames, the ExifTool dump,
and the two DJI data tracks) to IHV/EXPERIMENTS/video-frames-20260527/, in S3 and on the Mac
Studio. MODE is one of:

- copy: copy each source object to its new key on the server, skip a new key that already has
  the same size, and check that every new key exists with the source size. An object of one
  part must also keep its ETag.
- delete: run the same check, then delete the source keys with plain deletes. A plain delete
  adds a delete marker, so S3 keeps the last version. The Job never sends a version ID. Run
  it only after the Mac Studio trees have moved, because the nightly upload adds back any file
  that SORTED still holds.
"""

# The Job script below holds long S3 keys.
# ruff: noqa: E501

import sys
from pathlib import Path

import yaml

IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"
    "8e37ce9dfc017efbb23f6e90b4d8ca477bb3f93b1671b2f5b9de2bdd041ded83"
)
SOURCE = "IHV/SORTED/UGCS/Big-3/2026-05-25/m3m/DJI_202605251334_004/"
TARGET = "IHV/EXPERIMENTS/video-frames-20260527/UGCS/Big-3/2026-05-25/m3m/DJI_202605251334_004/DJI_20260525133707_0001_F_point0/"
FRAMES = "DJI_20260525133707_0001_F_point0_frames/"
FILES = ("all_metadata.json", "dji_meta.djmd", "dji_debug.dbgi")

SCRIPT = r'''
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config

MODE, SOURCE, TARGET, FRAMES = sys.argv[1:5]
FILES = sys.argv[5:]
BUCKET = "ihv-cenic"
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"], config=Config(max_pool_connections=64, retries={"max_attempts": 10, "mode": "adaptive"}))


def listing(prefix):
    out = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
        for o in page.get("Contents", []):
            out[o["Key"]] = (o["Size"], o["ETag"])
    return out


def plan():
    """Return {source key: (target key, size, etag)} for the four items."""
    frames = listing(SOURCE + FRAMES)
    pairs = {k: (TARGET + "frames/" + k[len(SOURCE + FRAMES):], *v) for k, v in frames.items()}
    for name in FILES:
        head = s3.head_object(Bucket=BUCKET, Key=SOURCE + name)
        pairs[SOURCE + name] = (TARGET + name, head["ContentLength"], head["ETag"])
    return pairs


def check(pairs):
    """Return the source keys whose target is missing, has another size, or another one-part ETag."""
    have = listing(TARGET)
    bad = []
    for key, (target, size, etag) in pairs.items():
        got = have.get(target)
        if got is None or got[0] != size or ("-" not in etag and got[1] != etag):
            bad.append(key)
    extra = sorted(set(have) - {t for t, _, _ in pairs.values()})
    return bad, extra


if MODE in ("copy", "delete"):
    pairs = plan()
    print(json.dumps({"step": "plan", "objects": len(pairs), "bytes": sum(v[1] for v in pairs.values()), "frames": sum(1 for k in pairs if k.startswith(SOURCE + FRAMES))}), flush=True)
    if len(pairs) < 4:
        sys.exit("the source holds no frames, stop")
else:
    sys.exit(f"unknown mode {MODE}")

if MODE == "copy":
    bad, extra = check(pairs)
    if extra:
        sys.exit(f"the target holds {len(extra)} keys that the source does not, such as {extra[0]}, stop")

    def copy(key):
        s3.copy({"Bucket": BUCKET, "Key": key}, BUCKET, pairs[key][0])

    with ThreadPoolExecutor(32) as pool:
        list(pool.map(copy, bad))
    print(json.dumps({"step": "copy", "copied": len(bad), "kept": len(pairs) - len(bad)}), flush=True)

bad, extra = check(pairs)
print(json.dumps({"step": "check", "objects": len(pairs), "missing_or_different": len(bad), "extra": len(extra), "examples": (bad + extra)[:3]}), flush=True)
if bad or extra:
    sys.exit("the target does not match the source, stop")

if MODE == "delete":
    keys = sorted(pairs)
    errors = []
    for i in range(0, len(keys), 1000):
        result = s3.delete_objects(Bucket=BUCKET, Delete={"Objects": [{"Key": k} for k in keys[i:i + 1000]], "Quiet": True})
        errors += result.get("Errors", [])
    remaining = listing(SOURCE)
    left = [k for k in keys if k in remaining]
    print(json.dumps({"step": "delete", "deleted": len(keys) - len(errors), "errors": errors[:3], "still_listed": len(left)}), flush=True)
    if errors or left:
        sys.exit("some source keys remain, stop")
print("done", flush=True)
'''


def main() -> None:
    """Write the Job YAML of one mode."""
    mode, out = sys.argv[1], Path(sys.argv[2])
    if mode not in ("copy", "delete"):
        raise SystemExit("MODE must be copy or delete")
    args = [
        "/bin/sh",
        "-c",
        'exec python3 -c "$SCRIPT" "$@"',
        "_",
        mode,
        SOURCE,
        TARGET,
        FRAMES,
        *FILES,
    ]
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"frames-move-{mode}-1222",
            "namespace": "ihv-cenic",
            "labels": {"app.kubernetes.io/name": "frames-move"},
        },
        "spec": {
            "backoffLimit": 0,
            "podFailurePolicy": {
                "rules": [
                    {"action": "Ignore", "onPodConditions": [{"type": "DisruptionTarget"}]}
                ]
            },
            "activeDeadlineSeconds": 7200,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "frames-move"}},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
                    "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                    "affinity": {
                        "nodeAffinity": {
                            "preferredDuringSchedulingIgnoredDuringExecution": [
                                {
                                    "weight": 100,
                                    "preference": {
                                        "matchExpressions": [
                                            {
                                                "key": "topology.kubernetes.io/region",
                                                "operator": "In",
                                                "values": ["us-west"],
                                            }
                                        ]
                                    },
                                }
                            ]
                        }
                    },
                    "containers": [
                        {
                            "name": "move",
                            "image": IMAGE,
                            "command": args[:3],
                            "args": args[3:],
                            "env": [
                                {"name": "AWS_EC2_METADATA_DISABLED", "value": "true"},
                                {"name": "SCRIPT", "value": SCRIPT},
                            ],
                            "envFrom": [{"secretRef": {"name": "s3-credentials"}}],
                            "resources": {
                                "requests": {"cpu": "2", "memory": "2Gi"},
                                "limits": {"cpu": "2", "memory": "2Gi"},
                            },
                            "securityContext": {"allowPrivilegeEscalation": False},
                        }
                    ],
                },
            },
        },
    }
    out.write_text(yaml.safe_dump(job, sort_keys=False, width=100))
    print("wrote", out)


if __name__ == "__main__":
    main()
