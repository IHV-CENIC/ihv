# Current Dagster Sorting Workflow

This document describes the sorting behavior implemented under `ingestion/`. It is a
current-state operator guide for the Dagster unsorted-intake and sorted-media validation paths.
It explains how one S3 upload becomes a proposed block match, why a set remains in review, and
which later job is allowed to copy or move objects.

The sorting workflow is report-first and approval-gated. The intake and production jobs inspect
objects and write JSON, CSV, and Markdown artifacts. They do not copy, tag, move, or delete S3
objects. `operator_review_actions_job` is the separate guarded write path, and it requires an
explicit operator decision before copy/tagging.

The deployed schedules are nightly inventory/report refreshes: sorted-media metadata runs at
`03:00 UTC` and the unsorted review table runs at `04:00 UTC`. No event-driven S3 notification
watcher is currently deployed.

## Entry points

There are four related Dagster surfaces:

1. `operator_review_table_job` is the primary unsorted review run. It discovers each unsorted
   set as a dynamic output, extracts that set in its own step pod, merges the partial reports,
   and materializes the operator review table.
2. `map_ingestion_production_pipeline_job` runs the numbered report chain. Stages 1 through 3
   build the intake, spatial assignment, and canonical destination reports. Later stages plan
   derivatives, locate storage, register ready records, and apply catalog publish decisions.
3. `standalone_sorted_media_metadata_report_job` scans source capture sets in the existing
   sorted tree (generated `/derivatives/` subtrees are excluded), runs the same current intake
   set assembly used by the unsorted report, repeats the metadata/GPS matching against the
   path's block, and emits mismatch and split findings for operator review.
4. `operator_review_actions_job` consumes approved unsorted decisions and can execute guarded
   copy/tagging. `operator_sorted_mismatch_corrections_job` is the corresponding approved
   correction path for already-sorted prefixes.

The normal unsorted source is:

```text
s3://ihv-cenic/IHV_UPLOAD/_unsorted/
```

The boundary source in the cluster is the typed live PostGIS `gis.map_catalog_boundaries`
table. The intake candidate prefix defaults to `IHV/SORTED/BLOCKS`. The asset-organization
stage rewrites ready candidates to the canonical
`IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/` layout before approval planning. Read-only
boundary queries retry transient PostGIS connection failures up to five times, with 31 seconds
of total backoff. Credential, SQL, and boundary-data errors fail without a retry. Each attempt
opens and closes its own connection.

## The decision sequence

For every unsorted upload, the workflow performs these steps in order.

### 1. Inventory and discard placeholders

The S3 scanner lists objects below the configured unsorted prefix. The scanner discards empty
keys, known ignored placeholder names, and exact Nextcloud desktop temporary parts named
`*-chunking-<transfer-id>-<chunk-count>-<chunk-index>`. Nextcloud orphan health belongs to the
Mac archive watchdog's separate `nextcloud-temp-files` audit, not this report. Each remaining
object keeps its bucket, key, relative path, size, `LastModified`, and ETag. A configured
processed-copy report can also exclude objects already accounted for by a previous sorted copy.

The scanner does not infer a block from the S3 prefix. At this point the path is only evidence
for grouping and source detection.

The production sorted and unsorted report jobs join the shared token-specific lease queue under
`IHV_UPLOAD/_coordination/media-inventory.lock.d/` before this listing and retain their queue
candidate through final artifact publication. The backup Mac's nightly reconciliation and
upload use the same S3-server-ordered queue, so reporting waits for an active sync and
uploading waits for an active report. Dagster report leases are limited to 13 hours: one hour
beyond the run launcher's 12-hour hard deadline. A forcibly terminated report therefore keeps
its safety margin without blocking the next nightly upload for the queue's 36-hour default.

### Coverage review policy

The current area-coverage policy is defined in
[`capture_coverage_policy.json`](../ingestion/config/capture_coverage_policy.json). The
September 18 operator decision lowers the threshold from 90% to **85%**. An individual set is
complete at 85% or above. An incomplete set qualifies through a reviewed same-day group only
when its union covers **more than 85%** of the assigned boundary. Count overlap once. Do not
combine capture dates. Keep each source folder and all approved boundary associations.

Apply this policy to measured footprint intersection area, not GPS-point shares or sampled
boundary-containment scores. Keep individual coverage, group coverage, and uncovered estimates
in each review and approval record. Classify missing evidence as unknown. GPS footprints remain
estimates; use valid raster pixels for final orthomosaic coverage when available.

The read-only area estimator is
[`capture/coverage_review.py`](../ingestion/media/capture/coverage_review.py). It reads
[`reviewed_capture_scans.json`](../ingestion/config/reviewed_capture_scans.json). It checks the
source file listing and each sidecar SHA-256. PostGIS measures the union of separate scan hulls
within the assigned boundary in UTM zone 10. The manifest stores zero-based GPS ranges. The
output keeps excluded ranges and reasons. The scheduled unsorted intake job definition calls
this estimator after its review-table report. Its separate area report keeps individual
decisions and unions reviewed sets only when their capture date and assigned boundary match.
New sets need reviewed scan selections; an unreviewed set does not acquire an inferred coverage
estimate from the schedule.

A sorted copy must match the reviewed relative filenames and sizes. S3 ETags can change during
a copy. The estimator checks the telemetry bytes with SHA-256. A pitch band can narrow video
ranges. A reviewed range must also bound a return flight with unchanged pitch. Empty sidecars
add no footprint. Missing scan evidence gives `unknown` coverage. The estimator runs for
explicit reviews. Scheduled intake does not yet generate area estimates. See
[RETURN_FLIGHT_COVERAGE.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/RETURN_FLIGHT_COVERAGE.md)
for the scan review and live replay.

This policy governs operator area reviews and planned coverage tags. The automatic spatial
matcher's full-containment field is a separate geometric test. Historical reports and applied
move receipts retain their original policy; the latest coverage assessment supersedes their
current completeness classification. The September 18 approved M3M move queue was applied and
later reconciled against live S3 paths; see
[the move reconciliation](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/map/DEFERRED_M3M_MOVE_RECONCILIATION.md).
Future batches still require source review. Mixed-boundary approvals retain every association
and do not invent one block destination before the mission layout is supported.

### 2. Group objects into logical capture sets

`ingestion.intake.unsorted.grouping.group_path` determines the set key from the relative object
path:

- `i360` objects are grouped by the `VID_YYYYMMDD_HHMMSS_XX_NNN` capture token or canonical
  `LRV_YYYYMMDD_HHMMSS_01_NNN.lrv` proxy name. The two-digit video camera token is not part of
  the set key, so the resulting group is based on date, time, and sequence. The grouper rejects
  a suffix-preserving LRV filename instead of treating it as a compatible proxy.
- `a7cr`, `iphone`, `phone`, and `glasses` folders are intake containers rather than set
  boundaries. The grouper analyzes each video or still stem independently. It determines the
  capture date and GPS block before grouping. Matching A7CR `.ARW` and `.HIF` files share their
  stem and remain one logical still capture. Sony A7CR labels, device-labelled iPhone folders,
  Android phone aliases, and supported Meta/Ray-Ban glasses labels normalize to their stable
  source token.
- `mini` objects use a `DJI_YYYYMMDDHHMMSS[_NNN]` key when the file extension participates in
  Mini grouping: `.jpg`, `.jpeg`, `.lrf`, `.mp4`, or `.srt`. The grouper rejects a Mini object
  without a supported DJI timestamp/index key. There is no folder-grouping fallback.
- `m3m` objects use the first DJI capture-folder match in the path and otherwise fall back to a
  `DCIM` child folder or the parent path.
- Other paths use their parent directory. The grouper normalizes the first path segment to the
  source token `a7cr`, `glasses`, `i360`, `iphone`, `m3m`, `mini`, `phone`, or `unknown`.

Drone path groups are the unit of classification, date inference, GPS matching, review, and
eventual approval. A7CR, I360, phone, and glasses media starts as one independently analyzed
capture or file stem. After assignment, the grouper merges ready members into exactly one
action set for each `<source>/<capture-date>/<field-block>` tuple. There is no folder-boundary
or timestamp-gap merge rule. The resulting set has one review/approval/move identity and one
sorted destination, while retaining every member source file and original member path as audit
evidence. Media is never merged across sources, days, or blocks.

### 3. Record file evidence

Each file record includes its extension, media/sidecar role, media kind, filename date/time
tokens, multispectral band token, camera suffix, S3 metadata, and required extractor tools.
When enabled, the report can also include bounded ExifTool, ffprobe, GDAL, and Rasterio output.

The intake collects GPS evidence from two possible sources:

1. Parseable text sidecars are `.csv`, `.gpx`, `.mrk`, and `.srt`. `.nav` and `.obs` are
   recognized GPS-sidecar extensions but are not currently parsed into points by the sidecar
   GPS parser.
2. Embedded GPS can be sampled from video, `.arw`, `.dng`, `.heic`, `.heif`, `.hif`, `.jpg`,
   `.jpeg`, `.tif`, and `.tiff` media through the ExifTool-backed loader. The same extraction
   retains camera make/model and Exif capture time when present. It is bounded by the
   configured file, byte, point, and set limits and is cached by S3 object identity.

For the normal review configuration, embedded extraction is attempted only when the set has no
parsed sidecar points. `MAP_UNSORTED_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS=true` opts into
extracting both. Spatial assignment combines available sidecar and embedded points.
Split-candidate sectioning uses sidecar evidence when any sidecar points exist and otherwise
uses embedded evidence.

### 4. Infer the capture date

The intake selects the destination date from these sources, in order:

1. A `YYYY-MM-DD`, `YYYY_MM_DD`, or `YYYY-MM-DD`-like dated path segment. For Mini sets, one
   valid filename date shared by all dated member names takes precedence when it conflicts with
   the folder date. Mixed or invalid filename dates do not override the folder.
2. A filename date token matching `YYYYMMDD`, using the first normalized date in sorted order.
3. Embedded camera metadata: `DateTimeOriginal`, then a QuickTime `CreationDate` with a UTC
   offset, then `CreateDate`. An XMP `DateCreated` in the same file must name the same second
   as `CreationDate`. An iPhone video writes `CreateDate` in UTC without an offset, up to 144
   seconds after the capture. The intake reads a time without an offset as Pacific.
4. A namespace-qualified XMP capture timestamp from `DateTimeOriginal`, `DateCreated`, or
   `CreateDate`.
5. The date portion of the latest S3 `LastModified` value.

If none is available, the candidate uses `_unknown_date` and receives a review reason. A date
inferred from S3 modification time is recorded as such in `extracted_metadata` so we can
distinguish it from capture metadata.

### Match glasses captures to I360 GPS

The complete intake and merge paths match glasses files without native GPS to timestamped I360
samples before source/day/block grouping. Capture time comes from embedded metadata, a
same-stem XMP sidecar, or a filename timestamp. Upload time is not matching evidence.
Timezone-aware timestamps use UTC for comparison. Camera timestamps without an offset use
Pacific local time.

A match requires an I360 track that spans the capture timestamp and a nearest sample within 60
seconds. Equal-distance samples in one track use the earlier sample. Conflicting positions
across tracks or at the same timestamp remain unresolved. Each inferred file records the source
I360 key and ETag, GPS timestamp, coordinate, and time difference. The normal field-block
classifier then assigns the inferred coordinate. Native GPS is retained. Sony A7CR files do not
use this inference.

The optional `--i360-reference-report-path` CLI argument adds I360 files from a sorted or
unsorted report. Dagster exposes `i360_reference_report_path` and the
`MAP_UNSORTED_I360_REFERENCE_REPORT_PATH` default. The current unsorted input also supplies
I360 tracks. Old coordinate-only caches cannot supply timestamps and must be refreshed.

### 5. Classify the source and media

`classify_media_signals` evaluates the source token, sampled names, and observed suffixes in
this order:

1. `i360` source or `.insv`/`.lrv` content becomes `i360_row_video` / `i360` with `high`
   confidence.
2. `.ply`, `.las`, `.laz`, `.splat`, or `.ksplat`, or a `sparse` path containing `.bin`, `.db`,
   or `.ini`, becomes `derived_3d_asset` / `3d` with `high` confidence.
3. An `m3m` source with `.tif`/`.tiff` data and `_MS_`, `_NIR`, `_RE`, or `multispectral` name
   evidence becomes `drone_multispectral` / `multispectral` with `high` confidence.
4. Video suffixes `.lrf`, `.m4v`, `.mp4`, or `.mov` become `drone_rgb_video` / `video`. iPhone
   paths or filenames with `timelapse`, `time-lapse`, or `time lapse` become `drone_rgb_video`
   / `timelapse`.
5. Image or raster suffixes `.arw`, `.dng`, `.heic`, `.heif`, `.hif`, `.jpg`, `.jpeg`, `.png`,
   `.tif`, or `.tiff` become `drone_rgb_image` / `rgb`.

For unsorted intake, RGB image/video results are `medium` confidence for the known `a7cr`,
`glasses`, `iphone`, `m3m`, `mini`, and `phone` source tokens. Device-labelled folders such as
`iphone16` normalize to the `iphone` source, while `Sony A7CR` normalizes to `a7cr`. The same
suffixes under an unknown source receive `needs_review`. The classifier carries its reasons
into the sorting candidate and review queue. Classification does not by itself select a block.

## How GPS points become a block match

### 6. Build the source-specific spatial context

Before point-in-polygon matching, the workflow reads typed PostGIS rows into two explicit
namespaces: physical `vineyard_blocks` and UgCS `ugcs_route_boundaries`. The persisted
`boundary_type` supplies the category. A display name ending in `boundary` does not. The
workflow then creates a `SpatialCaptureContext` containing the source, asset class, modality,
and set-level altitude summary. That context filters the already typed route namespace while
retaining the physical-block namespace:

- A7CR, I360, iPhone, phone, and glasses media keeps field-block polygons only. All
  route-boundary polygons, including Big-number routes, are excluded before matching.
- M3M and Mini keep field blocks and non-Big route boundaries. Big-number route boundaries are
  removed unless the capture passes the M3M multispectral altitude gate below.
- Other or unknown sources also lose Big-number route boundaries. A non-Big route boundary can
  remain as evidence for those sources, but a route boundary is never a canonical automated
  sorting block.

Within the UgCS route namespace, Big-number routes are labels matching
`Big <number>... boundary`. The name pattern only controls this capture-policy gate. It never
classifies a polygon as a route. Big routes are eligible only when all of the following are
true:

- the source is exactly `m3m`.
- classification identifies `drone_multispectral` or modality `multispectral`.
- the set-level average altitude is strictly greater than `50.0 m`.
- altitude provenance is exclusively relative-height evidence or exclusively ellipsoid-height
  evidence.

`rel_alt`/`RelativeAltitude` satisfies the relative-height branch. Current M3M MRK route data
often exposes `Ellh`, which satisfies the ellipsoid fallback. `HMSL`, `GPSAltitude`,
`AbsoluteAltitude`, generic altitude, and mixed reference summaries do not unlock Big routes.
I360 altitude is intentionally not used for this gate.

### 7. Match the GPS footprint to contained boundaries

The matcher removes invalid coordinates and `(0, 0)` placeholders. If no valid points exist,
boundaries are missing, or the source-specific filter leaves no applicable polygons, assignment
is `needs_review`.

For drone sets, the matcher first segments the ordered GPS sequence at jumps greater than both
100 metres and eight times the median step distance. It drops up to five points in a detached
leading or trailing segment only when that segment contributes no unique applicable field or
UgCS route-boundary evidence. Field and route identities remain typed during that decision, so
equal display names cannot collapse distinct evidence. The matcher separately trims up to five
contiguous H2/H4/I endpoint points when another field is represented. Raw GPS points remain in
the point-count evidence and capture path. Each retained substantive segment gets its own
convex hull, so disconnected flights do not create an artificial hull bridge. A single hull is
serialized as a GeoJSON `Polygon`. Multiple independent hulls use a `GeometryCollection` of
Polygons. This is intentional: legitimate time-segmented hulls can overlap or nest, which is
invalid as one GeoJSON `MultiPolygon` even though each hull is valid. Dropping additional GPS
points until the hulls stop overlapping would discard real capture evidence and is not the
geometry repair.

The matcher compares every retained hull with each applicable field or UgCS route boundary and
ranks fully contained boundaries by area. The smallest fully contained boundary is the best
fit. `boundary_fit.point_filter` records the threshold, discontinuities, retained count, and
excluded endpoint ranges used for the decision. `boundary_fit` schema version 4 serializes the
categories independently as `field_blocks` and `ugcs_route_boundaries`. Best-fit evidence uses
`block_id` for a physical field or `route_boundary_id` for a mission envelope alongside a
canonical `boundary_type`. Consumers do not recover either category from its name.
`identity_confidence` and `identity_percent` measure the share of capture points supporting
that identity. `coverage_completeness` independently records whether the capture footprint
covers the complete boundary, so a high-confidence route fragment can correctly remain
`partial`.

The assignment branches are:

- exactly one fully contained field, even when ordinary flight margins intersect adjacent
  fields: `gps_footprint_contains_field_block`, with high or medium identity confidence. If
  fewer than half of the points support that field while either a route contains at least 75%
  or the footprint has multiple disconnected GPS segments, the result is instead
  `contained_field_low_identity` and remains in review. It does not suggest the weak field. A
  separately typed route is suggested only when it has a strict GPS-point majority.
- multiple fully contained fields: `multi_block_boundary_containment`, review, with the
  smallest applicable field or a containing UgCS route retained as best-fit evidence.
- one or more fully contained route boundaries but no contained field:
  `gps_footprint_contains_route_boundary`. The result remains `needs_review`, uses
  `route_boundary_id`/`suggested_route_boundary_id`, and never populates `block_id`.
- some boundary coverage but no fully contained boundary: `partial_boundary_coverage`, review.
  A strict majority of all GPS points supplies the incomplete-flight suggestion. If no route
  has a strict majority, the top physical-field point identity supplies best-fit reporting.
  Partial boundary percentages with different sample denominators never choose the identity.
- fewer than three non-collinear coordinates: `insufficient_gps_footprint`, review.
- no intersection or footprint relationship: `nearest_block_review`, review, with a nearest
  field suggestion when available.

Point-intersection counts remain in the payload as supporting evidence and for single-block
sources. `block_counts` contains only physical fields. Overlapping mission-envelope hits use
`route_boundary_counts`. For I360, iPhone, phone, and glasses, one field wins directly when it
is the only hit. When several fields have hits, a strict majority of all valid points may
select exactly one field. A tie or no-majority result stays in review. These sources never
receive a route match or a multi-block destination.

After individual drone assignments are assembled into a report, immediate capture-time
neighbors from the same source and day are compared. If neither footprint contains a boundary
but their combined coverage completes it, both records receive a `combination_candidates`
entry. If one contributing set also contains a different field, that same record receives a
`mixed_combination_split_candidates` entry: its shared portion remains linked to the
combination block and its other field remains a split candidate. Combination and split labels
are therefore block-level, composable decisions rather than mutually exclusive set outcomes.

The same adjacency pass detects UAV battery-change continuations when consecutive sets have at
least 75% of their points in the same UgCS route, belong to the same Pacific-local calendar
day, and have at most 30 minutes between the earlier set's last media timestamp and the later
set's first. The adjacency pass converts aware timestamps to `America/Los_Angeles`. Naive
camera/path values are Pacific, while naive S3 last-modified fallbacks are UTC before
conversion. A set spanning Pacific midnight is not eligible. UAV altitude is a compatibility
gate: known references must agree and average altitude may differ by at most 15 metres. Missing
altitude produces at most medium confidence, while incompatible altitude prevents a match.
Ground imagery never uses altitude. A chain is high confidence only when every member has at
least 95% route identity and all altitude comparisons are known-compatible. Its evidence
separately reports member identity, combined boundary coverage, summed coverage, and overlap.
Summed coverage may exceed 100% when the resumed flight intentionally repeats waypoints.

Set-level `set_flags` keep capture quality separate from spatial identity:

- `route_continuation` identifies members of one detected route chain and keeps them in review
  for combined handling.
- `no_gps` explicitly identifies sets with no valid GPS metadata.
- `tiny` identifies a UAV still set with no more than two primary capture groups and two GPS
  points, or any video with a parsed duration under 60 seconds. When video duration is missing,
  one UAV video with at most 60 GPS samples is a conservative fallback. Route-continuation
  members are exempt from `tiny`, preventing legitimate small resumptions from being confused
  with aborted or accidentally started captures.

I360, phone, and glasses source/day/block grouping can change both set membership and the
available GPS evidence. After grouping, the final file membership and grouped spatial point
count are passed through the quality policy again. This prevents a first source member without
GPS from leaving a GPS-backed final group marked `no_gps`.

### 8. Decide whether a sorting candidate is ready

`candidate_block_id_for_assignment` returns a block only when assignment confidence is `high`
or `medium`. It then rejects any route-boundary label and any weak route-boundary best fit. A
field block plus a reliable capture date and classification with no review reasons produces a
`sorting_candidate.status` of `ready`.

Otherwise the candidate is `needs_review`. Its destination is still rendered using placeholders
so the report is actionable:

```text
IHV/SORTED/BLOCKS/<block-or-_review>/<date-or-_unknown_date>/<source>/<set>/
```

The later asset-organization stage rewrites only ready candidates to the canonical layout:

```text
IHV/SORTED/BLOCKS/<field-block>/<YYYY-MM-DD>/<source>/<set>/
```

No candidate status authorizes S3 writes. Approval is a separate gate.

## Source-specific outcomes

| Source                                 | What it can match automatically                                                                  | What forces review                                                                                             | Split behavior                                                               |
| -------------------------------------- | ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| A7CR / I360 / iPhone / phone / glasses | Exactly one field, including a strict majority of valid point hits, with a reliable capture date | No GPS, a tied/no-majority result, missing date, or classification issue                                       | Never creates split rows. Ready media groups by source, day, and block       |
| M3M multispectral                      | One smallest field fully contained by the capture footprint                                      | Partial/multiple fields, route-only evidence, failed Big-route altitude gate, missing date/GPS, or class issue | Nonadjacent contained fields or qualified ordered evidence can create splits |
| M3M RGB/video                          | One smallest field fully contained by the capture footprint                                      | Big routes are filtered. Partial, route, and multiple-field fits remain review evidence                        | May create boundary or ordered-evidence splits and combination candidates    |
| Mini RGB/image/video                   | One smallest field fully contained by the capture footprint                                      | Big routes are filtered. Partial, route, and multiple-field fits remain review evidence                        | May create boundary or ordered-evidence splits and combination candidates    |
| Unknown/other                          | A contained field only when no remaining source/classification reason blocks it                  | Unknown source, unsupported classification, missing date/GPS, route evidence, or ambiguous footprint relations | Generic combination and split policy applies                                 |

The review queue is intentionally more conservative than the candidate status: it records an
`unknown_source_type` item whenever the extracted source is unknown or classification is
`needs_review`. The queue does not perform the final S3 write. The operator approval manifest
is the final authorization check.

## Split-candidate rules

Split detection is a review aid for a genuinely mixed set. It does not copy or delete files by
itself. A drone footprint that fully contains fields in more than one physical adjacency
component is immediately marked as a boundary-fit split candidate. When ordered GPS evidence is
also available, the detector can add contiguous-section evidence using the rules below.

The ordered field-section rules are:

1. Match each ordered point against applicable polygons, preferring a field block over an
   overlapping route boundary for section labeling.
2. Exclude route-boundary points from split sections, but retain their counts as report
   evidence.
3. Treat small `H2`, `H4`, or `I` runs as context using the split policy's minimum of three
   points or `2%` of candidate points. Context media must still resolve to one child before a
   plan can execute. It is never silently duplicated across children.
4. Require at least two field blocks, at least two points per block, and at least two ordered
   contiguous sections.
5. Build a separate GPS footprint for each ordered route section. A section is executable only
   when it fully contains its target boundary or a time-adjacent combination candidate proves
   the missing coverage. Until then it remains potential evidence and cannot override a
   contained primary block merely because its absolute point share is nontrivial.
6. Reject revisits when repeated-section points exceed `25%` of candidate points. Exactly `25%`
   is allowed.
7. Reject more than three ordered sections. Three is the maximum actionable split count.

I360, iPhone, phone, and glasses sources are rejected before sectioning, and the review-table
renderer repeats the single-block-source, route-best-fit, and maximum-three-section guards so
stale cached payloads cannot leak old split rows into the operator table. A split row is still
a review row: it requires a `split` decision from us that names the target blocks. A mixed
combination/split marker also remains review-only and keeps the linked combination block
visible in the JSON/CSV evidence.

## Review and write gates

The unsorted review table exposes one base row per set and, when the split rules pass, one row
per ordered section. Review categories include:

- `missing_timestamp`
- `missing_gps`
- `block_assignment_pending`
- `ambiguous_block_assignment`
- `combination_candidate`
- `route_continuation_candidate`
- `split_candidate`
- `tiny_capture`
- `unknown_source_type`

We can approve one block, reject a set, set a reviewed block, or choose `split` with a comma-
or newline-separated list of blocks. The action job then builds an approval manifest and
rollback manifest. Focused tests keep form and editable-sheet parsing plus retired-vocabulary
rejection separate from candidate mutation, safe splitting, artifact writing, and workflow
recursion guards. Copy/tagging requires:

1. an explicit approved decision.
2. source keys and ETags that still match the report.
3. destinations that are absent or pass the guarded existing-destination check.
4. both copy/tagging trigger and execution settings enabled.

Normal copy/tagging verifies the destination copy before deleting the source object and records
the operation. General-purpose S3 has no native move: its move command is copy followed by
delete. That ordering is mandatory loss prevention for non-versioned buckets. Versioned buckets
can recover a delete-marked source, but use the same ordering because deletion still hides the
current source and approval records do not retain a source `VersionId` for a later
historical-version copy. The atomic `RenameObject` operation is limited to S3 Express One Zone
directory buckets, outside this path-style S3-compatible transport contract. Split approval is
accepted only when every media file maps to exactly one verified route section. It creates one
destination per reviewed field block, duplicates all complete sidecars into each destination,
writes a `_SPLIT SET - from set ..._.txt` lineage marker before media moves, and refuses
unresolved or multiply assigned media. Rollback deletes destination copies only after
source-object and ETag preflight checks.

## Existing sorted-tree validation

The sorted-media metadata job applies the same GPS evidence and source-specific polygon filters
to the existing `IHV/SORTED/BLOCKS` tree. It additionally parses the path as
`<block>/<date>/<source>/<set>` and compares the path block with the GPS assignment:

- a different field block produces a `spatial_discrepancy` finding.
- a route-boundary assignment or route-boundary suggestion does not by itself produce a move
  finding, because routes are not canonical blocks.
- a split candidate produces a `split_candidate` finding and takes precedence over a spatial
  discrepancy for that set.
- time-adjacent partial footprints that jointly cover one boundary produce a
  `combination_candidate` finding in the general validation and dedicated set-relation report,
  including mixed combination/split evidence when applicable. The tag-mismatch artifact
  excludes combination-only findings.
- sorted siblings with the same capture date, source, and set name can suppress a duplicate
  split finding when their existing path blocks already cover every split block.

The mismatch CSV/Markdown artifacts contain actual path/classification/spatial/split findings.
`sorted-media-set-relations.{json,csv,md}` separately lists reciprocal combination-marker plans
and classifies repeated capture identities as tracked splits, tracked combinations, untracked
legacy split candidates, unverified duplicates, or true duplicates with exact relative-path and
byte-size inventories. Both Markdown derivatives share the same map-ingestion cell serializer.
False-like values stay empty. The serializer removes surrounding whitespace, flattens line
breaks, and escapes backslashes and table separators. Multipart S3 copies may have different
ETags despite identical content, so cross-path duplicate classification does not treat the
multipart layout suffix as a content difference. At sorted-report merge time, a combination
becomes `tracked_combination` only when every reciprocal marker named by its plan exists under
the corresponding set path. Fully marked members are ready and emit `review_action: none`.
Missing or one-sided markers remain `tracked_combination_pending_marker` and retain their
review finding. `operator_sorted_mismatch_corrections_job` only moves or deletes sorted objects
when explicitly executed from an approved correction plan. Its dry-run mode remains the
default. An approved `duplicate_cleanup` row may retire a rejected prefix without overwriting
the retained prefix, but only after exact full-prefix count, byte-total, and suffix/size
inventory hashes still match the review evidence. Non-derived source objects must be a
byte-size subset of the retained set. A size exception requires explicit SHA-256 evidence that
the decoded source frames are an exact prefix of a longer retained video. Execution re-lists
both prefixes, requires live bucket versioning, verifies the retained evidence again, and only
then version-deletes the rejected source. After the job finishes, it publishes
`sorted-media-mismatch-apply-report.json` to the configured Dagster S3 report root so the
backup-machine pre-upload reconcile can pull the apply report directly. That stable report
retains the cumulative successful prefix ledger across later correction batches and dry runs.

## Code ownership map

These focused owners implement the behavior in this document:

- `ingestion/dagster/unsorted/intake_parallel.py` - dynamic unsorted review job and report
  artifacts.
- `ingestion/dagster/reports/parallel_report_sets.py` - dynamic set mapping and run-isolated
  partial-report persistence shared by sorted and unsorted media jobs.
- `ingestion/dagster/config/schema.py` - direct default/type-to-Dagster-Field conversion shared
  by specialized asset decorators without changing their local configuration keys.
- `sorted_media_scan_contracts.py` - canonical sorted source plus immutable set and scan
  records shared without importing S3 execution.
- `s3_scanner.py` - S3 listing, object filtering, parent-prefix grouping, and scan
  construction.
- `metadata_file_contracts.py` - extension sets, sidecar-loader typing, and shared file
  role/kind policy without extractor dependencies, including the primary-media-kind set and the
  sidecar-excluding predicate used by capture counts, capture windows, and split evidence.
- `metadata_report_files.py` - extractor-backed common file records plus sidecar pairing and
  bounded text-summary payloads.
- `report_sets.py` - stable report source, set, path, and filename accessors shared by
  downstream report stages and lineage reconciliation, including the normalized capture source
  resolved across extracted, path, and candidate projections and the set reference used to name
  cross-set candidate members.
- `extractor/recording_config.py` - immutable recording options, shared runner,
  Rasterio-reader, and S3-materializer types, and config construction without
  temporary-download effects.
- `extractor/object_recording.py` - complete per-object admission, command and Rasterio
  execution, bounded output decoding, and normalized outcomes. Private local execution binds
  one selected input and actual settings. S3 acquisition retains its concrete adapter.
- `extractor/output_summary.py` - pure per-report status and tool aggregation.
- `extractor/recording.py` - threaded output attachment to report file collections.
- `metadata_report/report.py` - full-inventory sorted-report entrypoint.
- `metadata_report/fanout.py` - per-set discovery, cache routing, construction, and merge
  entrypoints for parallel and selected-set workflows.
- `ingestion/dagster/production/assets.py` - ordered production stages.
- `ingestion/intake/unsorted/options.py` - unsorted source defaults and immutable discovery,
  extraction, cache, and report settings shared without importing S3 orchestration.
- `ingestion/intake/unsorted/report.py` - S3 discovery, set assembly, per-set caching, and
  report merging.
- `ingestion/intake/unsorted/paths.py` - grouping, source, date, and placeholder destination
  fields.
- `ingestion/intake/unsorted/metadata.py` and `classifier.py` - file evidence and
  classification.
- `single_block_source_grouping_policy.py` and `single_block_source_grouping.py` - canonical
  readiness, typed sorted/unsorted identity projection, lineage, and assignment policy plus
  source/day/block record projection for I360, iPhone, phone, and glasses.
- `ingestion/intake/unsorted/sets.py` - shared media set assembly.
- `metadata_report/set_cache.py` - one bound per-set cache scope for source, inventory, content
  options, and boundary revision; identity is recomputed at lookup and publication.
- `metadata_report/assembly.py` - complete sorted inspection and adaptation, cache annotations,
  validation, and complete report assembly.
- `ingestion/intake/unsorted/embedded_gps_records.py` - eligible unsorted file selection plus
  extracted, oversized, and sidecar-satisfied record metadata.
- `ingestion/intake/unsorted/embedded_gps.py` - typed extraction limits, cache coordination,
  and single/batch loader dispatch without record-policy exports.
- `ingestion/intake/unsorted/embedded_gps_cache.py` - shared cache identity, metadata
  envelopes, local JSON persistence, and local/S3 dispatch for sorted and unsorted extraction.
- `gps_evidence/embedded_cache_s3.py` - reusable bounded boto3 client, cache-URI validation,
  streaming GET cleanup, PUT serialization, and direct-S3 error translation.
- `set_validation/records.py` and `set_validation/findings.py` - sorted-set grouping and
  classification plus path, classifier, split, and spatial review-finding policy.
- `ingestion/catalog/live/spatial_boundary_source.py` and
  `ingestion/catalog/live/postgis_reference.py` - typed current boundary loading and revision
  ownership directly from PostGIS.
- `spatial_kml.py` - typed physical-block and UgCS-route parsing for explicit KML/KMZ archive
  import and parser tests.
- `spatial_boundary_labels.py` - Big-route naming policy within the already typed UgCS route
  namespace.
- `ingestion/spatial/capture/context.py` and `ingestion/spatial/capture/boundary_policy.py` -
  source- and altitude-specific polygon scope.
- `ingestion/spatial/footprints/points.py` and `ingestion/spatial/footprints/geometry.py` -
  endpoint/home-point filtering plus discontinuity-safe segmented convex-footprint construction
  and serialization.
- `ingestion/spatial/footprints/boundary_geometry.py` and
  `ingestion/spatial/footprints/boundary_fit.py` - direct polygon coverage and field-adjacency
  measurement plus report-facing smallest contained-boundary ranking.
- `ingestion/spatial/assignment/block_assignment.py` - complete evidence collection and private
  bound containment, point-vote, confidence, and review policy.
  `ingestion/spatial/assignment/best_fit.py` retains shared suggestions.
- `ingestion/spatial/assignment/contract.py` and `ingestion/spatial/assignment/payload.py` -
  immutable assignment data plus stable optional-field serialization, separated from
  review/block/route payload builders.
- `ingestion/spatial/capture/set_relations.py` - time-adjacent combination candidates and
  composable mixed combination/split annotations.
- `set_relation_candidates.py` - the idempotent append shared by every cross-set relation
  collection, so rebuilt reports never stack an equivalent candidate twice.
- `ingestion/spatial/capture/route_continuations.py` - time, route-identity, and
  UAV-altitude-compatible battery-change continuation chains.
- `set_quality_flags.py` - explicit no-GPS, tiny-capture, and continuation flags kept separate
  from spatial match identity.
- `sorted_combination_lineage.py` and `set_validation/duplicate_lineage.py` - reciprocal marker
  indexing, per-record combination state, and duplicate classification over the shared report
  filename contract.
- `ingestion/intake/unsorted/sorting_candidate.py` and `sorting_candidates.py` - ready/review
  status and payload, including the single owner of the needs-review transition that
  continuation, mixed split, and tiny-capture detection all use to withhold automatic sorting.
- `sorted_split_candidate_plan.py` - complete reviewed split plans with private media inventory
  and section assignment, ordered safety gates, sidecar duplication, and lineage.
- `ingestion/intake/split_candidates/evidence.py` - shared ordered GPS and capture-group
  evidence.
- `ingestion/intake/split_candidates/report.py` - complete report eligibility, private point
  matching and context analysis, section admission, and payload assembly.
- `ingestion/intake/split_candidates/sections.py`,
  `ingestion/intake/split_candidates/routes.py`, and `split_candidate_policy.py` - shared
  contiguous sections, independent route-footprint and disconnected-boundary evidence, and
  tunable thresholds.
- `filename_metadata.py` - capture-token parsing, date/timestamp rendering, and stable
  report-file ordering shared by sorted and unsorted scans, review tables, and split planning.
- `common.values.text_values` - present optional-value stripping, lowercase ASCII alphanumeric
  keys, false-like report text, identifier slugs, and Markdown report-cell escaping shared by
  map report/catalog fields, UgCS CSV cells, GPS headers, altitude tags/labels, capture-source
  aliases, source/day/block grouping, dataset identity, lineage, and mismatch artifacts without
  absorbing their field, format, classification, fallback, or length policy.
- `common.values.numeric_values` - loose non-negative and zero-clamping positive integer
  coercion plus guarded one-decimal percentages shared by direct-ODM inventory tiers, split
  planning, mismatch rows, and spatial analysis while those modules retain resource,
  availability, and report policy.
- `mismatch/report.py` - complete mismatch reports, private finding projection, CSV schema,
  paired Markdown labels and fields, and ordered artifact writes.
- `mismatch/report_values.py` - domain-specific percentage, block-count, and split-section
  formatting.
- `mismatch/contracts.py` and `mismatch/generated_objects.py` - shared S3 identity and
  planning-session contracts plus collision-safe generated text objects. The session binds the
  source root, listing capability, and accumulated plan across row types.
- `mismatch/plan_builder.py` - complete move, split-object, and combination-marker planning.
  Private split sessions bind source admission, child routing, lineage markers, source
  retention, and summary counts. Duplicate-retirement verification retains its shared owner
  because both planning and execution use it.
- `mismatch/s3_transport.py`, `mismatch/s3_verification.py`, `mismatch/execution_context.py`,
  `mismatch/destination_preflight.py`, `mismatch/execution.py`, and `mismatch/corrections.py` -
  operation-specific AWS object mutation, destination verification, shared execution context,
  conflict-backup preflight, guarded copy/write/delete execution, and report-lifecycle
  coordination for those plans. Raw listing and pagination come from repository-wide
  `common.s3.cli` with the correction runtime's bounded CLI timeout options.
- `review_queue.py` - operator-facing review routing.
- `ingestion/review/table/base_rows.py` - complete base evidence projection, including private
  GPS source selection, inferred samples, coordinate formatting, timestamps, and duplicate
  cells.
- `ingestion/review/table/rows.py` - complete duplicate-aware row fan-out, private split
  admission, identities and destinations, normal-row fallback, stable order, and source-row
  counts.
- `ingestion/review/table/split_cells.py` - split-candidate review-table columns, blank cells,
  and section evidence serialization.
- `review_decisions.py` and `review_sheet_decisions.py` - direct form normalization and typed
  editable-sheet action policy.
- `ingestion/review/actions/workflow.py` - complete workflow artifacts with private decision
  merging, candidate amendment, metadata, stable filenames, and ordered report persistence.
- `ingestion/review/actions/candidate_updates.py`, `ingestion/review/actions/split_sets.py`,
  and `ingestion/review/actions/updates.py` - reviewed block destination mutation, safe
  split-child materialization, and top-level decision routing.
- `asset_organizer.py`, `approval/candidates.py`, `approval/rollback_operations.py`,
  `approval/manifests.py`, and `approval/workflow.py` - canonical destinations, forward copy
  plans, guarded rollback deletes, composed approval payloads, and manifest filesystem writes.
- `ingestion/review/actions/copy_requests.py` - complete approved marker/copy/delete lifecycle,
  bounded source-group concurrency, selection-complete deletion, and stable report assembly.
- `ingestion/review/actions/copy_report.py` - pure copy result payloads and summary counts.
- `ingestion/review/actions/rollback_requests.py`, `ingestion/review/actions/s3_operations.py`,
  and `ingestion/review/actions/s3_transport.py` - rollback report execution, guarded
  mutations, and source checks. `ingestion/storage/s3_clients.py` gives review actions their
  bounded client.

When behavior changes, update this document together with the owning module's tests and
`map/TODO.md`.
