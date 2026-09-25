# ODM delay review

## June 1 completed jobs

The June 1 Big 2 CephFS processor finished on September 21, 2026. Its workspace upload finished
on September 22. It processed 6,935 images. The dataset stage took 13,360 seconds (3 hours 42
minutes 40 seconds). OpenSfM took 39,240 seconds. OpenMVS took 11,067 seconds. The recorded
options have `skip_3dmodel: false`. Its uploaded orthophoto TIFF is 8,337,935,532 bytes. The
retained benchmark has SHA-256
`22b1be2114ea0c02df8a50e6d5ea66cd05d3258f23aaa74ad7575ec825ebf7eb`. During the September 20
run, undistortion workers waited on CephFS I/O without CPU throttling.

A June 1 Big 1 node-local processor finished on September 22. It processed 2,805 images. Its
dataset stage took 58 seconds. OpenSfM took 2,267 seconds. OpenMVS took 4,139 seconds. Its
recorded options have `skip_3dmodel: true`. The processor and COG Jobs succeeded. The uploaded
orthophoto TIFF is 3,064,394,278 bytes. This completed post-policy job confirms that the new
option reached ODM and that the job produced an orthophoto. Its benchmark has SHA-256
`7740378fdb4e57bffa650b86ab37495cd750bb1c5aed185fde13184851dedac9`.

The Big 1 and Big 2 jobs differ in source count, capture, workspace, and 3D mesh option. The
local path finished its dataset stage quickly. These runs do not isolate the effect of storage.
Big 2 is complete and needs no workspace migration. A future storage comparison needs the same
images, options, resource profile, and output checks.

The ignored evidence file `tmp/odm-delay-20260924/stage-comparison.json` records the S3 keys,
ETags, sizes, timestamps, SHA-256 digests, stage times, and options. S3 retains the source
benchmarks and options under each set's `IHV/PUBLISHED/.../derivatives/odm/` prefix.

## Geometry guard

The March 25 `_004` capture used mixed nadir and oblique views and remains excluded from
ordinary ODM admission. Its 964 by 668 km cloud extent is a failure example, not a calibration
set for an eligible nadir threshold. Its saved reconstruction has a roughly 116 by 316 m source
camera GPS span. Even after a 100 m boundary reduced the horizontal cloud to 288 by 416 m, its
665 m vertical span remained a quality concern.

Four completed June sets with nadir RGB headers supplied a check of typical spans. Their
spectral pitch was not fully audited in this comparison:

| Set           | Images | Source GPS span, m | Final cloud span, m | Cloud height span, m |
| ------------- | -----: | -----------------: | ------------------: | -------------------: |
| June 1 Big 1  |  2,805 |          802 × 900 |         706 × 1,011 |                   69 |
| June 1 Big 2  |  6,935 |        742 × 1,396 |         845 × 1,506 |                  122 |
| June 8 Big 2  |  6,290 |        1,379 × 944 |       1,495 × 1,093 |                  250 |
| June 17 Big 2 |  6,440 |        753 × 1,392 |         853 × 1,488 |                  107 |

The GPS spans use all cached image coordinates and an approximate local metre scale. The cloud
spans come from each retained georeferenced PDAL summary after ODM completed. These outputs
help set conservative limits; they do not prove what every future capture needs. Their S3
object keys, ETags, sizes, timestamps, and SHA-256 digests are in the ignored file
`tmp/odm-geometry-20260924/calibration.json`.

For a standard processor admitted after the versioned orientation preflight, ODM now stops
after point filtering. PDAL checks the filtered PLY before meshing. The guard blocks a
horizontal span above the larger of 2 km or ten times the largest source GPS span. It blocks a
height span above the larger of 500 m or five times the source altitude span. It also blocks
missing source GPS or invalid bounds. It writes `odm_geometry_guard.json` in the workspace and
does not crop the point cloud or remove source images. ODM resumes at meshing only after the
check passes. The first phase benchmark is saved separately before resuming.

The measured March 25 failure and its bounded vertical outlier both fail this rule. A synthetic
PLY check in the pinned ODM 3.6.2 image confirmed the PDAL bounds format. The test suite checks
the generated Job script and the guard's pass and block records. The rule still needs a newly
admitted live nadir Job before its production behavior is verified.

The first Dagster image built for this guard failed service startup after SQLAlchemy 2.1 chose
the uninstalled `psycopg` driver for Dagster's PostgreSQL URL. The prior image was restored.
The replacement pins SQLAlchemy 2.0.52 and checks the selected `psycopg2` driver during image
build. Its published-image verifier passed. On September 24 Pacific time, the West v2 run
launcher, daemon, and webserver moved to immutable digest
`sha256:e1aebc83e900de16f623d835c4f408de13dd4cace0bbbf311b9843a273d316de`. Both Pods became
ready. The webserver returned HTTP 200, and the deployed image imported and ran the guard's
representative pass check. No newly admitted nadir processor has exercised the guard.
