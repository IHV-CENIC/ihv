# ODM COG boundary coverage screen

The repository publisher now measures valid COG pixels inside each assigned vineyard block or
UgCS route boundary before catalog registration. It reads current boundary geometry from
PostGIS. The raster read uses a 2,048 by 2,048 sampling grid and the COG alpha band, or a
declared nodata mask. The screen requires boundary area equal to at least 1,000 sample cells
and 99% valid sampled area in each assigned boundary. A missing boundary, validity mask, or low
coverage fails the review.

The COG overview grid samples valid pixels. The review divides their sampled area by the full
boundary polygon area. Pixels outside the COG therefore count as uncovered even when every
pixel inside it has valid alpha. Local tests cover both an internal gap and a COG cropped to
half its assigned block.

The published path identifies the boundary type. A UgCS path names one route or a group of
routes. The review maps each folder name to its typed PostGIS record and checks every route in
a group. This also handles older UgCS plans that store a route folder name in `block_id`. The
same rule checks each vineyard block in a grouped `BLOCKS/Cb+Cc` path. Missing Cb or Cc
coverage holds the whole product.

The September 26 grouped-block lookup passes local tests and the isolated published-image
check. The live daemon resolves `Cb+Cc` as separate Cb and Cc boundaries. The webserver and
daemon use image digest `95b26ce0cc21346d7099a1366ff64f68ba2cfcd01af178362a662d1d88e97b13`, and
the run launcher names the same image. Both Deployments became ready, and the webserver
returned HTTP 200. The February 8 native audit later found complete Cc coverage but
insufficient Cb coverage; only separate Cc products were published. See
[ORIENTATION_SOURCE_AUDIT.md](ORIENTATION_SOURCE_AUDIT.md).

A transient boundary or COG read error leaves publication waiting for another tick. The
controller saves the counts, fraction, mask source, boundary IDs, and decision in a durable
review report. A failed review prevents catalog registration. The COG remains available for
inspection.

The 99% threshold holds products with more than 1% uncovered area inside a declared target. It
allows small edge differences from overview sampling. This is a coarse screen. It cannot find
narrow row gaps below the grid scale, distorted rows with valid pixels, cross-band
misalignment, or absolute position errors. Review those properties separately before accepting
image quality.

## Retained COG check

On September 25, a read-only replay used the checked-in boundary GeoJSON exported from the same
PostGIS boundary table. The table shows the 2,048 pixel result. Boundary area is divided by
sample cell area to give an equivalent cell count. A few valid-cell counts exceed that area
estimate at the polygon edge; the reported valid share is capped at 100%.

| Product             | Valid sample cells | Boundary equivalent cells | Valid share | Decision |
| ------------------- | -----------------: | ------------------------: | ----------: | -------- |
| June 1 Big 1        |          1,562,867 |                 1,562,864 |   100.0000% | Pass     |
| June 1 Big 2        |          1,254,855 |                 1,254,864 |    99.9992% | Pass     |
| June 8 Big 2        |            980,178 |                   980,204 |    99.9974% | Pass     |
| June 17 Big 2       |          1,229,698 |                 1,229,724 |    99.9979% | Pass     |
| June 17 joint Big 2 |            699,499 |                   699,524 |    99.9964% | Pass     |
| June 17 joint Big 3 |            360,779 |                   360,771 |   100.0000% | Pass     |
| June 17 joint Big 4 |            453,931 |                   453,926 |   100.0000% | Pass     |
| July 27 H4          |          2,149,387 |                 2,388,223 |    89.9994% | Hold     |

The source COG URLs and first sampling script are in
`tmp/june17-comparison-20260923/product-urls.json` and
`tmp/june17-comparison-20260923/boundary_alpha_sample.py`. That first script clipped the
boundary to the COG grid and overstated H4 coverage as 93.74%. The corrected replay script and
result are in `tmp/june17-comparison-20260923/replay_boundary_gate.py` and
`tmp/june17-comparison-20260923/cog-coverage-gate-replay.json`. The scripts, COG URLs, and
corrected result are archived at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-cog-coverage-20260925/evidence.tgz`.
The archive SHA-256 is `ae7cfd68b6638491cc86b430140e791f1f3a99092ffa28ad11b2dcb93f319f8b`. S3
readback matched the local archive.

## Rollout status

Local tests use valid and gapped synthetic rasters. The live daemon and webserver now use image
`sha256:95b26ce0cc21346d7099a1366ff64f68ba2cfcd01af178362a662d1d88e97b13`. On September 27, the
deployed webserver ran `review_cog_coverage` against both public February 8 Cc COGs and the
current PostGIS Cc boundary. RGB passed with 753,472 valid sample cells over 753,469
boundary-equivalent cells, capped at 100%. Spectral passed with 752,067 valid cells over
753,409 boundary-equivalent cells, or 99.82%. This read-only check exercised the deployed
function but not the scheduled publication path. Keep the quality-policy task open until an
admitted RGB job and an admitted multispectral job reach the screen. Review row geometry and
band alignment on representative outputs. The screen makes no absolute accuracy claim. The
[RTK and GCP audit](ODM_RTK_GCP_AUDIT.md) records the missing checkpoints.
