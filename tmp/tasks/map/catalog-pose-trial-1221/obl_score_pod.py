"""Score one oblique trial in the Pod: full rotation against the tags, and gimbal roll."""

import json
import math
import os
import sys
import boto3
import numpy as np

s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
root = "IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/" + sys.argv[1] + "/"


def load(key):
    """Read one JSON file of the trial from S3."""
    return json.loads(s3.get_object(Bucket="ihv-cenic", Key=root + key)["Body"].read())


gate, rec = (
    load("evidence/trial-pose-gate.json"),
    load("outputs/opensfm/reconstruction.json")[0],
)


def rot(r):
    """Return the rotation matrix of an OpenSfM axis-angle vector."""
    th = np.linalg.norm(r)
    k = np.array(r) / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def tag_axes(heading, tilt):
    """Return the world-to-camera rotation of a camera tag heading and tilt."""
    y, p = math.radians(heading), math.radians(tilt)
    fwd = np.array([math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), math.sin(p)])
    top = np.array([-math.sin(p) * math.sin(y), -math.sin(p) * math.cos(y), math.cos(p)])
    return np.stack([np.cross(fwd, top), -top, fwd])


angles, roll = [], []
for r in gate["rows"]:
    R = rot(rec["shots"][r["name"]]["rotation"])
    Rt = tag_axes(r["true"], r["tag_tilt"])
    angles.append(math.degrees(math.acos(max(-1, min(1, (np.trace(R @ Rt.T) - 1) / 2)))))
    roll.append(math.degrees(math.asin(max(-1, min(1, (R.T @ np.array([1.0, 0, 0]))[2])))))
a, ro = np.array(angles), np.array(roll)
print(
    json.dumps(
        dict(
            trial=sys.argv[1],
            shots_in_model=len(rec["shots"]),
            gate_rows=len(a),
            gate_bad=gate.get("bad"),
            rotation=dict(
                median=round(float(np.median(a)), 1),
                p90=round(float(np.percentile(a, 90)), 1),
                max=round(float(a.max()), 1),
                over10=int((a > 10).sum()),
                over20=int((a > 20).sum()),
            ),
            roll=dict(
                median=round(float(np.median(ro)), 1),
                p10=round(float(np.percentile(ro, 10)), 1),
                p90=round(float(np.percentile(ro, 90)), 1),
                over10=int((abs(ro) > 10).sum()),
            ),
        )
    )
)
