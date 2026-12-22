"""Write the one-off Job that replaces one published ODM orthophoto with a trial map.

Usage: python3 publish_fix.py SET OUT.yaml [RUN]

RUN names a later Job of the same set, such as r2, after a failed Job.

With our per-set approvals of December 21 and 22, the Job runs these steps in one script and
stops at the first failure:

1. Copy every object of the published set prefix to the private archive prefix
   _backups/catalog-pose-fix-1221/<published prefix>, and check that the archive has the same
   keys and sizes. A partial archive from a failed Job is completed with a copy-only sync. An
   archive with a key or a size that the source does not have stops the Job.
2. Convert the trial orthophoto to a COG with the options of the production full-resolution COG
   Job (ingestion/odm/direct/fullres_cog_jobs.py), and check its size and band count.
3. Copy the trial ODM outputs to <published prefix>derivatives/odm-pose-1221/. The prefix must
   be empty, so no object is overwritten. The old derivatives/odm/ stays.
4. Copy the COG over <published prefix>odm_orthophoto.cog.tif, then check the stored size and
   read the public COG back over HTTPS.

The catalog record, the STAC item, and the TiTiler cache change in separate steps.
"""

# The Job script below and the published prefixes are long shell lines and S3 keys.
# ruff: noqa: E501

import shlex
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"
    "8e37ce9dfc017efbb23f6e90b4d8ca477bb3f93b1671b2f5b9de2bdd041ded83"
)
CLAIM = "map-direct-odm-scratch-west-v1"
ARCHIVE_ROOT = "_backups/catalog-pose-fix-1221/"
PUBLIC = "https://s3-west.nrp-nautilus.io/ihv-cenic/"
NEW_DERIVATIVES = "derivatives/odm-pose-1221/"
SETS = {
    "h2-006": {
        "published": "IHV/PUBLISHED/BLOCKS/H2/2025-08-29/M3M/DJI_202508291500_006/",
        "trial": "trial-h2-0829-006-pose-1221-off27",
    },
    "h2-005": {
        "published": "IHV/PUBLISHED/BLOCKS/H2/2025-08-29/M3M/DJI_202508291436_005/",
        "trial": "trial-h2-0829-005-pose-1221-off",
    },
    "cd1213": {
        "published": "IHV/PUBLISHED/BLOCKS/Cd/2025-12-13/m3m/mission-2025-12-13-cd-contribution-repair/",
        "trial": "trial-cd1213-repair-pose-1221",
    },
    "cacc0807": {
        "published": "IHV/PUBLISHED/UGCS/Ca-Cc/2026-08-07/m3m/DJI_202608071139_001/",
        "trial": "trial-cacc-0807-001-pose-1221-w",
    },
    # Approved December 22 after the Q check. Its archive is 223.5 GB.
    "big0727": {
        "published": (
            "IHV/PUBLISHED/UGCS/Big-1+Big-2+Big-3+Big-4/2026-07-27/m3m/mission-2026-07-27-"
            "big-1-still-boundary-big-2-still-boundary-big-3-still-boundary-"
            "big-4-still-boundary/"
        ),
        "trial": "trial-big-0727-joint-pose-1221",
    },
}
# Trial outputs copied beside the old derivatives, relative to the workspace.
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
    "trial-pose-gate.json",
    "trial-odm.log",
    "trial-dense-odm.log",
    "trial-source-listing.txt",
)
# Written only by heading_offset.py, so only trials with a heading offset have it.
OPTIONAL_OUTPUTS = ("images.tags.json",)
COG_OPTIONS = (
    "-of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER "
    "-co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE"
)


def script(key: str, published: str, trial: str) -> str:
    """Return the publication script of one set."""
    archive = ARCHIVE_ROOT + published
    q = shlex.quote
    outputs = " ".join(q(o) for o in OUTPUTS)
    optional = " ".join(q(o) for o in OPTIONAL_OUTPUTS)
    return f"""set -euo pipefail
S3() {{ aws --endpoint-url "$S3_ENDPOINT_URL" s3 "$@"; }}
P={q(published)}
A={q(archive)}
W=/west/{q(trial)}
N="${{P}}{NEW_DERIVATIVES}"
listing() {{ S3 ls --recursive "s3://ihv-cenic/$1" | awk -v p="$1" '{{k=substr($0, index($0, p) + length(p)); print k "\\t" $3}}' | sort; }}

echo "step 0: checks"
test "$(cat "$W/trial-exit-code")" = 0
test -s "$W/odm_orthophoto/odm_orthophoto.tif"
missing=0
for o in {outputs}; do test -e "$W/$o" || {{ echo "missing $o"; missing=1; }}; done
test "$missing" = 0
if [ -n "$(S3 ls --recursive "s3://ihv-cenic/$N" | head -1)" ]; then echo "$N is not empty, stop"; exit 1; fi

echo "step 1: archive $P to $A"
listing "$P" > /work/source.tsv
test -s /work/source.tsv
if [ -n "$(S3 ls --recursive "s3://ihv-cenic/$A" | head -1)" ]; then
  listing "$A" > /work/archive.tsv
  if [ -n "$(comm -23 /work/archive.tsv /work/source.tsv | head -1)" ]; then echo "archive has keys or sizes that the source does not, stop"; exit 1; fi
  echo "archive holds $(wc -l < /work/archive.tsv) of $(wc -l < /work/source.tsv) objects, copy the rest"
fi
# Without --delete, sync only copies. It skips an archive object of the same size that is newer than its source.
S3 sync --only-show-errors "s3://ihv-cenic/$P" "s3://ihv-cenic/$A"
listing "$A" > /work/archive.tsv
cmp /work/source.tsv /work/archive.tsv
echo "archive holds $(wc -l < /work/archive.tsv) objects, $(awk -F'\\t' '{{s+=$2}} END{{print s}}' /work/archive.tsv) bytes, same keys and sizes"
S3 cp --only-show-errors /work/archive.tsv "s3://ihv-cenic/{ARCHIVE_ROOT}manifests/{key}.tsv"

echo "step 2: COG"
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

echo "step 3: trial outputs to $N"
for o in {outputs}; do S3 cp --only-show-errors "$W/$o" "s3://ihv-cenic/$N$o"; done
for o in {optional}; do
  if [ -e "$W/$o" ]; then S3 cp --only-show-errors "$W/$o" "s3://ihv-cenic/$N$o"; else echo "no $o"; fi
done
S3 ls --recursive "s3://ihv-cenic/$N"

echo "step 4: replace ${{P}}odm_orthophoto.cog.tif"
grep -q "^odm_orthophoto.cog.tif	" /work/archive.tsv
S3 cp --only-show-errors /work/odm_orthophoto.cog.tif "s3://ihv-cenic/${{P}}odm_orthophoto.cog.tif"
size=$(stat -c %s /work/odm_orthophoto.cog.tif)
stored=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "${{P}}odm_orthophoto.cog.tif" --query ContentLength --output text)
echo "local $size stored $stored"
test "$size" = "$stored"
python3 - {q(PUBLIC + quote(published) + "odm_orthophoto.cog.tif")} /work/odm_orthophoto.cog.tif <<'PY'
import json, sys
import rasterio
from rasterio.warp import transform_bounds
with rasterio.open('/vsicurl/' + sys.argv[1]) as remote, rasterio.open(sys.argv[2]) as local:
    same = (remote.width, remote.height, remote.count, remote.transform) == (local.width, local.height, local.count, local.transform)
    if not same: raise SystemExit('public COG differs from the local COG')
    print(json.dumps({{'public_size': [remote.width, remote.height], 'bands': list(remote.descriptions),
                      'bounds_wgs84': transform_bounds(remote.crs, 'EPSG:4326', *remote.bounds)}}))
PY
echo "published"
"""


def main() -> None:
    """Write the Job YAML of one set."""
    key, out = sys.argv[1], Path(sys.argv[2])
    spec = SETS[key]
    name = f"catalog-pose-publish-{key}-1221"
    if len(sys.argv) > 3:
        name += f"-{sys.argv[3]}"
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": "ihv-cenic",
            "labels": {
                "app.kubernetes.io/name": "catalog-pose-publish",
                "app.kubernetes.io/component": "map-trial",
            },
        },
        "spec": {
            "backoffLimit": 0,
            # A node failure evicts the Pod with a DisruptionTarget condition. The Job then
            # starts a new Pod, which resumes the archive. A script failure ends the Job.
            "podFailurePolicy": {
                "rules": [
                    {"action": "Ignore", "onPodConditions": [{"type": "DisruptionTarget"}]}
                ]
            },
            # The archives hold 92 GB (Cd), 110 GB (Ca-Cc), and 224 GB (Big).
            "activeDeadlineSeconds": 21600,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "catalog-pose-publish"}},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
                    "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                    "nodeSelector": {"topology.kubernetes.io/region": "us-west"},
                    "containers": [
                        {
                            "name": "publish",
                            "image": IMAGE,
                            "command": ["/bin/bash", "-c"],
                            "args": [script(key, spec["published"], spec["trial"])],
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
