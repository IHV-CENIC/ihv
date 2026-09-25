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
set for an eligible nadir threshold. A fail-fast guard still needs measured camera and cloud
geometry from eligible nadir captures before it can block processing.
