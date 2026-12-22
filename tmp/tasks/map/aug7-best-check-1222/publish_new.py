"""Write the one-off Job that publishes the August 7 B North `prior` orthophoto for the first time.

Usage: python3 publish_new.py OUT.yaml

The set has no published product. With our approval of December 22 ("if prior is the best we
can do, publish it"), the Job runs these steps in one script and stops at the first failure:

0. Check the trial exit codes and outputs. The planned COG key must be absent, and
   derivatives/odm/ under the published prefix must be empty, so no object is overwritten. The
   preserved October checkpoint under derivatives/odm-checkpoints/ is not touched.
1. Convert the trial orthophoto to a COG with the options of the production full-resolution COG
   Job (ingestion/odm/direct/fullres_cog_jobs.py), and check its size and band count.
2. Copy the trial ODM outputs to derivatives/odm/, the production layout of the plan. Copy the
   source RTK summary and source manifest of the October production preflight from the
   checkpoint to derivatives/odm/. All 1,232 trial images match that manifest by SHA-256.
3. Copy the COG to <published prefix>odm_orthophoto.cog.tif, check the stored size, and read the
   public COG back over HTTPS.

The catalog records and STAC items change in a separate step.
"""
# ruff: noqa: E501 - the publish script below is a shell template, kept on whole lines.

import shlex
import sys
from pathlib import Path

import yaml

IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"
    "8e37ce9dfc017efbb23f6e90b4d8ca477bb3f93b1671b2f5b9de2bdd041ded83"
)
CLAIM = "map-direct-odm-scratch-west-v1"
PUBLIC = "https://s3-west.nrp-nautilus.io/ihv-cenic/"
PUBLISHED = "IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/"
TRIAL = "trial-aug7-bnorth-heading-1221-prior"
CHECKPOINT = (
    PUBLISHED + "derivatives/odm-checkpoints/"
    "map-odm-retry-drone-multispectral-20260807-b-north-dji-53df48fa/"
)
DERIVATIVES = "derivatives/odm/"
EVIDENCE = ("odm-source-rtk-summary.json", "odm-metadata-source-sha256.json")
OUTPUTS = (
    "odm_orthophoto/odm_orthophoto.tif",
    "opensfm/reconstruction.json",
    "opensfm/reconstruction.topocentric.json",
    "images.json",
    "cameras.json",
    "options.json",
    "odm_geometry_guard.json",
    "odm_georeferencing/odm_georeferenced_model.bounds.geojson",
    "odm_report/report.pdf",
    "trial-heading-gate.json",
    "trial-odm.log",
    "trial-dense-odm.log",
    "trial-dense-sparse.sha256",
)
COG_OPTIONS = (
    "-of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER "
    "-co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE"
)
# Nodes that cannot reach NRP S3 over TLS on December 22, and the review reader's list.
AVOID = sorted(
    {
        "dtn-sp.testbeds.rnp.br",
        "gpu-17.nrp.mghpcc.org",
        "hcc-chase-shor-c4705.unl.edu",
        "hpc-nrp-g1.nmsu.edu",
        "k8s-a100-01.suncorridor.org",
        "k8s-chase-ci-05.calit2.optiputer.net",
        "msu-nrp.aglt2.org",
        "nautilus-it-gpu05.fullerton.edu",
        "nautilus-it-gpu06.fullerton.edu",
        "nrp-c11.nysernet.org",
        "nrp-c17.nysernet.org",
        "pas.loui.net.internet2.edu",
        "ren-gp-argo-01.madren.org",
        "ry-gpu-08.sdsc.optiputer.net",
        "ucm-fiona01.ucmerced.edu",
    }
)


def script() -> str:
    """Return the publication script."""
    q = shlex.quote
    outputs = " ".join(q(o) for o in OUTPUTS)
    evidence = " ".join(q(e) for e in EVIDENCE)
    return f"""set -euo pipefail
S3() {{ aws --endpoint-url "$S3_ENDPOINT_URL" s3 "$@"; }}
P={q(PUBLISHED)}
C={q(CHECKPOINT)}
W=/west/{q(TRIAL)}
N="${{P}}{DERIVATIVES}"

echo "step 0: checks"
test "$(cat "$W/trial-exit-code")" = 0
test "$(cat "$W/trial-dense-exit-code")" = 0
missing=0
for o in {outputs}; do test -s "$W/$o" || {{ echo "missing $o"; missing=1; }}; done
test "$missing" = 0
for e in {evidence}; do S3 ls "s3://ihv-cenic/$C$e" > /dev/null || {{ echo "no $e in the checkpoint"; exit 1; }}; done
if S3 ls "s3://ihv-cenic/${{P}}odm_orthophoto.cog.tif" > /dev/null 2>&1; then echo "COG key exists, stop"; exit 1; fi
if [ -n "$(S3 ls --recursive "s3://ihv-cenic/$N" | head -1)" ]; then echo "$N is not empty, stop"; exit 1; fi
before=$(S3 ls --recursive "s3://ihv-cenic/$C" | awk '{{n++; s+=$3}} END{{print n, s}}')
echo "checkpoint before: $before"

echo "step 1: COG"
gdal_translate {COG_OPTIONS} "$W/odm_orthophoto/odm_orthophoto.tif" /work/odm_orthophoto.cog.tif
python3 - "$W/odm_orthophoto/odm_orthophoto.tif" /work/odm_orthophoto.cog.tif <<'PY'
import json, subprocess, sys
source = json.loads(subprocess.check_output(['gdalinfo', '-json', sys.argv[1]]))
cog = json.loads(subprocess.check_output(['gdalinfo', '-json', sys.argv[2]]))
if source.get('size') != cog.get('size'): raise SystemExit('COG size changed')
if len(source.get('bands', [])) != len(cog.get('bands', [])): raise SystemExit('COG band count changed')
if cog.get('metadata', {{}}).get('IMAGE_STRUCTURE', {{}}).get('LAYOUT') != 'COG': raise SystemExit('not a COG layout')
print(json.dumps({{'size': cog.get('size'), 'bands': [b.get('description') for b in cog['bands']]}}))
PY
ls -l /work/odm_orthophoto.cog.tif

echo "step 2: trial outputs and source evidence to $N"
for o in {outputs}; do S3 cp --only-show-errors "$W/$o" "s3://ihv-cenic/$N$o"; done
for e in {evidence}; do S3 cp --only-show-errors "s3://ihv-cenic/$C$e" "s3://ihv-cenic/$N$e"; done
for e in {evidence}; do
  a=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "$C$e" --query ContentLength --output text)
  b=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "$N$e" --query ContentLength --output text)
  echo "$e checkpoint $a copy $b"; test "$a" = "$b"
done
S3 ls --recursive "s3://ihv-cenic/$N"

echo "step 3: publish ${{P}}odm_orthophoto.cog.tif"
if S3 ls "s3://ihv-cenic/${{P}}odm_orthophoto.cog.tif" > /dev/null 2>&1; then echo "COG key appeared, stop"; exit 1; fi
S3 cp --only-show-errors /work/odm_orthophoto.cog.tif "s3://ihv-cenic/${{P}}odm_orthophoto.cog.tif"
size=$(stat -c %s /work/odm_orthophoto.cog.tif)
stored=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "${{P}}odm_orthophoto.cog.tif" --query ContentLength --output text)
echo "local $size stored $stored"
test "$size" = "$stored"
python3 - {q(PUBLIC + PUBLISHED + "odm_orthophoto.cog.tif")} /work/odm_orthophoto.cog.tif <<'PY'
import json, sys
import rasterio
from rasterio.warp import transform_bounds
with rasterio.open('/vsicurl/' + sys.argv[1]) as remote, rasterio.open(sys.argv[2]) as local:
    same = (remote.width, remote.height, remote.count, remote.transform) == (local.width, local.height, local.count, local.transform)
    if not same: raise SystemExit('public COG differs from the local COG')
    print(json.dumps({{'public_size': [remote.width, remote.height], 'bands': list(remote.descriptions),
                      'bounds_wgs84': transform_bounds(remote.crs, 'EPSG:4326', *remote.bounds)}}))
PY
after=$(S3 ls --recursive "s3://ihv-cenic/$C" | awk '{{n++; s+=$3}} END{{print n, s}}')
echo "checkpoint after: $after"
test "$before" = "$after"
echo "published"
"""


def main() -> None:
    """Write the Job YAML."""
    out = Path(sys.argv[1])
    name = "aug7-bnorth-publish-1222"
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": "ihv-cenic",
            "labels": {
                "app.kubernetes.io/name": "aug7-bnorth-publish",
                "app.kubernetes.io/component": "map-trial",
            },
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 7200,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "aug7-bnorth-publish"}},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
                    "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                    "nodeSelector": {"topology.kubernetes.io/region": "us-west"},
                    "affinity": {
                        "nodeAffinity": {
                            "requiredDuringSchedulingIgnoredDuringExecution": {
                                "nodeSelectorTerms": [
                                    {
                                        "matchExpressions": [
                                            {
                                                "key": "kubernetes.io/hostname",
                                                "operator": "NotIn",
                                                "values": AVOID,
                                            }
                                        ]
                                    }
                                ]
                            }
                        }
                    },
                    "containers": [
                        {
                            "name": "publish",
                            "image": IMAGE,
                            "command": ["/bin/bash", "-c"],
                            "args": [script()],
                            "env": [
                                {"name": "AWS_EC2_METADATA_DISABLED", "value": "true"},
                                {"name": "GDAL_CACHEMAX", "value": "8192"},
                                {"name": "GDAL_DISABLE_READDIR_ON_OPEN", "value": "EMPTY_DIR"},
                            ],
                            "envFrom": [{"secretRef": {"name": "s3-credentials"}}],
                            "resources": {
                                # /work is an emptyDir, which counts against this limit.
                                "requests": {
                                    "cpu": "8",
                                    "memory": "32Gi",
                                    "ephemeral-storage": "40Gi",
                                },
                                "limits": {
                                    "cpu": "8",
                                    "memory": "32Gi",
                                    "ephemeral-storage": "48Gi",
                                },
                            },
                            "securityContext": {"allowPrivilegeEscalation": False},
                            "volumeMounts": [
                                {"name": "west", "mountPath": "/west", "readOnly": True},
                                {"name": "work", "mountPath": "/work"},
                            ],
                        }
                    ],
                    "volumes": [
                        {
                            "name": "west",
                            "persistentVolumeClaim": {"claimName": CLAIM, "readOnly": True},
                        },
                        {"name": "work", "emptyDir": {"sizeLimit": "40Gi"}},
                    ],
                },
            },
        },
    }
    out.write_text(yaml.safe_dump(job, sort_keys=False, width=100))
    print("wrote", out)


main()
