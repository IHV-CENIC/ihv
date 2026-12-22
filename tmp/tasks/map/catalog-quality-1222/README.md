# Catalog quality work, December 22

On December 22 we asked for five things after the
[catalog pose survey](../catalog-heading-survey-1221/README.md):

1. Rerun and replace the 14 oblique maps with broken or drifting poses, and hold them until
   then.
2. Check every published map for bent rows and holes, and correct what we can.
3. Move the 6 unsorted sets that are ready.
4. Review the 69 unsorted sets that need a block decision.
5. Review the sorted tree for sets that we should split or combine to cover whole blocks.

Times are Pacific.

## Holds on the oblique maps

[hold_maps.py](hold_maps.py) copies the three holds that already existed (March 3 G+N, March 25
F, and the July 27 combined Big map). The catalog record gets `processing_state: needs_review`.
The STAC item loses its assets, so the map draws no raster, and gets `ihv:quality_hold`,
`ihv:processing_state`, and `ihv:quality_hold_reason`. The COG in S3 does not change.

[holds.tsv](holds.tsv) names the 14 maps and the reason of each, from the survey counts. The
dry run passed for all 14. The write started at 07:47. Every record and item read back as
written, and the public STAC search returns the items with no asset
([holds-write.jsonl](holds-write.jsonl)). Each line of that file keeps the record and item from
before the hold, and `hold_maps.py restore` puts them back.

Ce 2025-12-16 `_005` also has an alternate map, `odm_orthophoto.legacy-cd.cog.tif`. The survey
did not measure it, because no camera model sits beside it. It stays published, and the row
sweep checks it.

## I360 moves

The 6 ready sets are row videos from October 16 and 17, each with one block: B North, P, F, Ca,
Cc, and Cb. Nothing else reads them from the upload area. `operator_review_actions_job` with
the six set IDs approved ran a dry run (`883913da`, 07:44), then the move (`8cf8790b`, 07:46 to
07:57). It moved 14 objects, 188,208,870,127 bytes, with no failure.

The bucket keeps versions and has no expiry rule, so each moved original stays as an earlier
version behind a delete marker. Each destination has the size of its original. The ETags differ
only in the part count of the multipart copy ([check](i360-moves-verify.txt)). The run also
wrote the alignment script for the backup Mac,
`align_local_sorted_to_s3_moves-20261222T154651Z-002.sh`.

## Row and hole sweep

[sweep.py](sweep.py) reads one vegetation band of each public map at 10 cm. It measures the row
direction in 30 m tiles that lie at least 90% in one block, and reports for each block the RMS,
95th percentile, and maximum deviation from that block's mean direction. It also counts holes
that valid pixels enclose. [blocks.geojson](blocks.geojson) holds the 39 block outlines from
PostGIS.

The July 3 Ca-Cc map, our clean control, gave an RMS of 0.95° in Ca, 0.57° in Cb, and 1.19° in
Cc. The sweep covers the 144 public maps with an asset ([maps.jsonl](maps.jsonl)) and the two
archived maps that we replaced on December 22, as known bad cases
([maps-sweep.jsonl](maps-sweep.jsonl)). It runs in the read-only Pod
[sweep-pod.yaml](sweep-pod.yaml) since 08:00.

## Oblique trials

The generator in [../catalog-pose-trial-1221](../catalog-pose-trial-1221/gen_catalog_trial.py)
now has one entry for each oblique set. Three small sets qualify the recipe on oblique captures
first: H5 2025-12-16 `_010` and Cd 2025-12-17 `_015` at −60°, and H2 2025-08-28 `_003` at −45°.
They started at 08:01 in us-west with the compact profile and run their dense stages whatever
the gate says.

## Sorting review inputs

[reports/](reports/) holds copies of the nightly reports of December 21 and 22: the unsorted
review table (75 sets, 69 that need review) and the sorted tree findings (134 flagged sets, 32
set relations).

- The survey journal of December 5 reads 24 qualified multispectral sets straight from
  `IHV_UPLOAD/_unsorted/`. 21 of them feed 25 public survey products. A move changes the keys
  that the journal names, so we check how discovery treats a moved source before we move these
  sets.
- The 36 multispectral split candidates of the sorted tree are UGCS Big route flights. The
  route folders hold them by design, and the survey products read them by route.
