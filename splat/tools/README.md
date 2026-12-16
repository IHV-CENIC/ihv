# Gaussian composition

Install the pinned CPU tool with `npm ci --prefix splat/tools`. The Python owner is
`ingestion.workflows.splat_composition.compose_gaussian_tiles(manifest_path, output_path)`. The
Node module is its internal worker. Training and GPU allocation stay with existing ingestion
owners.

The JSON manifest contains `tiles` and optional rectangular output `bounds`. Each tile needs an
`id`, local `ply` path, positive uniform 4 by 4 `transform`, XY ownership `bounds`, `last_x`
and `last_y`. The transform maps raw PLY coordinates into the common output frame. Ownership
bounds use that frame. Only tiles on the outer maximum include that boundary. The tile
rectangles must cover the output domain once, without gaps or overlaps.

Irregular captures can declare `uncovered_regions`, each with a unique `id`, XY `bounds` and
nonempty `reason`. These regions contribute no Gaussian rows. Together with trained tiles, they
must partition the declared domain. The receipt reports covered and uncovered areas in
`coordinate_units`, which callers can set to `metres`.

The owner checks finite SH3 inputs, transforms means, orientation, log-scales and directional
color, then publishes one new PLY. Source files stay unchanged. Each Gaussian mean has one
owner; its tails are not clipped at the boundary. Opacity values rounded to zero or one in the
tool's float representation receive a bounded correction before conversion back to logits. The
receipt reports that correction and retained counts for each tile.

Native float32 normalization matrices can have small rounding errors. The owner fits the
nearest positive uniform similarity, reports its relative correction and rejects corrections
above 1e-6. Reflections and larger distortions remain errors. Call `canonical_similarity` for
the same metadata check before staging large files.

Inputs need an established common frame. This tool does not align independent reconstructions
or prove a clean visual seam. Use overlapping training contexts and review the result. Retain
source splats, source hashes, frame transforms, output bounds and the composition receipt. See
[the qualified pilot](../BASELINE.md#first-adjacent-patch-composition-november-18).

## Memory

The worker holds data from every source tile until it writes the output, so the source total
sets most of its memory. On a local Apple silicon Mac with Node 26, its peak resident memory
was 0.63 GB, plus 0.515 bytes for each source byte, plus 106 bytes for each retained Gaussian.
This fit held within 2% from 0.71 to 5.59 GB of source splats. The Python owner added at most
3%. The real 100-patch run recorded a Node peak of 2.31 GB, and the fit gives 2.43 GB for it.
Size the memory request from the source total, and add headroom. A container memory figure can
also include page cache from the reads and writes. The `resources` object of the cohort receipt
keeps the container memory limit and peak, and the anonymous and file bytes at the end. It also
keeps the container CPU budget and the CPU seconds over the wall seconds of the composition.
See the [scale record](../../tmp/tasks/splat/composition-scale-1213/README.md).

## Cohort image

The `splat-compositor` image composes a cohort of trained tiles on CPU. It runs
`python -m ingestion.workflows.splat_cohort_composition REQUEST`. The request is a parameter
file with the cohort `id`, the output `bounds`, the `source_to_world` similarity,
`output_root`, `s3_prefix`, `steps_per_tile`, `uncovered_regions`, and `tiles`. Each tile names
its trained `work` folder, its XY `bounds`, `last_x`, and `last_y`.

The guarded trainer writes each tile `work` folder. Before it writes its own `result.json`, it
runs the compositor's SH3 payload audit on `exports/splat.ply`. A missing, truncated or
nonfinite export fails the trainer. The `gaussian_ply` object of the trainer result keeps the
Gaussian count, the hash, and the orientation and opacity ranges.

For each tile, the module checks the final checkpoint step and reads one
`dataparser_transforms.json`. It maps the trainer frame to the world and copies the export
after a SHA-256 check. Then it composes the cohort and copies the result to `output_root` and
to S3 under its hash. It reads the object back before it writes `result.json`.

An optional `spz_version` of 3 adds an SPZ copy of the composed PLY. SPZ holds the same
Gaussians in about 11 times fewer bytes, so a browser can load a cohort of dense tiles. The
pinned SplatTransform writes the copy with `spz_copy.mjs`, and the module refuses a copy whose
header does not hold the requested version, the Gaussian count of the PLY, and spherical
harmonics degree 3. The copy goes to `output_root` and to S3 beside the PLY, as
`stitched-<SPZ hash>.spz` with the PLY hash in its `source-sha256` metadata. The `spz` object
of `result.json` records it. The Splat viewer reads version 3. Its renders of a version 3 copy
from SplatTransform and from the viewer's own Spark encoder differ by a mean of 0.34 levels in
8 bits. [Record](../../tmp/tasks/splat/drone-detail-1215/README.md#spz-in-the-cohort-step)

An optional `maximum_standard_deviation`, in metres, drops each owned Gaussian whose widest
axis is larger after the tile transform. Large Gaussians near the edge of a cohort can show as
streaks far beyond it, because the XY core owns a Gaussian by its center only. Each tile row of
`result.json` then counts the dropped Gaussians as `oversized`, and the `ownership` text names
the cap. Without the parameter, the output stays the same.

`hold_tiles(request, tile_ids, reason)` turns named tiles into coverage holds for a variant.
