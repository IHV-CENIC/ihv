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

The owner checks finite SH3 inputs, transforms means, orientation, log-scales and directional
color, then publishes one new PLY. Source files stay unchanged. Each Gaussian mean has one
owner; its tails are not clipped at the boundary. Opacity values rounded to zero or one in the
tool's float representation receive a bounded correction before conversion back to logits. The
receipt reports that correction and retained counts for each tile.

Inputs need an established common frame. This tool does not align independent reconstructions
or prove a clean visual seam. Use overlapping training contexts and review the result. Retain
source splats, source hashes, frame transforms, output bounds and the composition receipt. See
[the qualified pilot](../BASELINE.md#first-adjacent-patch-composition-november-18).
