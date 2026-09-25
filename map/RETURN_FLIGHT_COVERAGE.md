# Reviewed scan coverage

The source track of `DJI_202607151114_003` has 375 MRK exposure positions. Its first 352
positions form the P/Q scan. Positions 352 through 374 form a straight return after Q. The
return crosses F. A single hull of the full track appears to cover 93.492% of F. The reviewed
selection keeps positions 0 through 351 and records the 23 excluded positions.

A live PostGIS replay measured F at **0%**, P at **98.707%**, and Q at **96.529%**. The raw F
intersection was 17,663.804 of 18,893.397 square metres. The reviewed F intersection was zero.
These GPS scan envelopes do not measure optical or raster coverage.

The full read-only replay matched all nine reviewed boundary ratios across the seven sets. The
comparisons used the unrounded values from both evidence archives.

The source evidence is
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/m3m-next10-20260918/evidence.tgz`
(SHA-256 `a0c8f59a801f172dfce71bad075bf59079a38018a29d2ea6b27efb59b134d890`). The older June 2
review is in `tmp/sorting-older10c-20260919/evidence.tgz`.
[`reviewed_capture_scans.json`](../ingestion/reviewed_capture_scans.json) records source
inventories, telemetry SHA-256 digests, GPS ranges, pitch bands, and boundary scope. It covers
five July 14 video sets, the July 15 P/Q still set, and the June 2 Cb video set.

`DJI_202606021411_001` kept its scan pitch during the return. For Cb, the reviewed ranges end
at position 1303 in the last D sidecar and 1305 in the last F sidecar. The pitch check alone
would keep the return. Do not apply this Cb selection to another boundary.

The July 14 videos use the reviewed -45 to -25 degree gimbal-pitch band. The estimator keeps
each contiguous interval separate. The final July 14 F set has one SRT with no GPS samples.
Another SRT has nine samples outside the pitch band. Neither adds a scan footprint or changes
the indexes in another sidecar.

The original unsorted folders were copied into `IHV/SORTED/` after the September reviews. The
estimator checks all relative filenames and sizes at the current sorted path. S3 copy changed
some ETags. The estimator also checks each telemetry sidecar SHA-256 before it uses the ranges.
A changed listing, sidecar, or boundary revision stops the estimate.

The estimator builds a separate hull for each scan interval. PostGIS measures their union with
the boundary in UTM zone 10. The output keeps scan ranges, excluded ranges and reasons, source
paths, and interval filters. The read-only command returns `unknown` if no scan footprint
exists.

## Clock alignment

The MRK timestamp uses GPS week and seconds. Convert it to UTC with the current 18-second GPS
to UTC difference. Compare the first MRK exposure with its `_0001_D` RGB filename in
`America/Los_Angeles`.

Nine July 15 and July 20 pairs show camera filename time **one hour ahead** of MRK time. After
the one-hour correction, their residuals range from -1.576 to +4.125 seconds. The July 15 P/Q
pair differs by 3602.920397 seconds, with a +2.920397-second residual. The estimator records
this offset for every MRK set. It stops if the first pair differs by more than ten seconds from
a whole-hour offset.

Grouping across MRK, SRT, and photo clocks requires this offset and matching capture intervals.
This review command does not form groups.

## Replay

Run the command in the map Dagster image with current S3 and read-only PostGIS access:

```sh
python -m ingestion.capture_coverage_review \
  --manifest ingestion/reviewed_capture_scans.json \
  --set DJI_202607151114_003 \
  --output /tmp/july15-scan-coverage.json
```

Omit `--set` to replay all seven sets. A future source move needs a new verified
`current_source_prefix` in the manifest. Keep the original reviewed source prefix and digest.
The area report is an explicit review input. Scheduled intake does not yet generate area
coverage. This replay does not approve assignments, group sets, move media, or tag objects.

## Rollout blocker

At 12:50 UTC on September 25, the GitLab registry answered manifest requests with its normal
401 authentication challenge. The repository registry probe then received HTTP 503 during the
GitLab token exchange for both the staged Dagster image digest and the digest used by the live
Deployments. GitLab's root and health URLs also returned 503 from this Mac; its health URL
returned 503 from a running Dagster Pod. The image manifests were not read. Verify the digest
after GitLab recovers, then deploy the controller and replay the reviewed coverage before
closing the task.
