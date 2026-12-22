# August 7 B North: best output, publish, and registration

On December 22 we rejected v3 (its orthophoto is warped and unusable) and chose to publish the
`prior` trial if it is the best output. This record compares the outputs, runs the v3 gates on
`prior`, and follows its first publish.

Files that hold coordinates of the vineyard stay out of Git: the publish log, the dry-run
output, the TiTiler check, the shift-check output, the production plan, and the catalog read.

## Comparison

| Measure                                   | v3     | `start` | `prior`  |
| ----------------------------------------- | ------ | ------- | -------- |
| B North valid                             | 99.59% | 99.851% | 99.987%  |
| Invalid area                              | 117 m² | 42.7 m² | 3.785 m² |
| Gap regions inside the block              | 0      | 1       | 0        |
| Mesh faces that span more than 3 m        | n/a    | 166     | 109      |
| Mesh faces that span more than 10 m       | 2,285  | 0       | 0        |
| Mesh vertices more than 20 m below median | 17,437 | 0       | 0        |
| Shots with a G peak NCC of 0.7 or more    | 67.8%  | n/a     | 97.1%    |

The `prior` and `start` values come from [count-prior.log](count-prior.log),
[count-start.log](count-start.log), and the mesh checks. The v3 values come from the
[trial record](../aug7-full-source-trial-1220/README.md). `prior` is the best output on each
measure.

## v3 gates on `prior`

Both gates pass:

- 99% valid pixels on B North: 456,374,911 of 456,435,235 pixels are valid (99.987%). The 3.785
  invalid m² lie in 3 edge regions, and no region is inside the block.
- A G peak NCC of 0.7 or more in 90% of shots: 297 of 306 shots (97.1%), median 0.963
  ([summary](bandcheck-prior-summary.json)). The band check finds each orthophoto band by its
  label, and each native band matches its own labeled band: G in 97%, R in 98%, RE in 90%, and
  NIR in 100% of shots.

## Source position

[rtk-dry.out](rtk-dry.out) gives the RTK summary of the 1,232 source photos: `RtkFlag` 16 for
all (a single-point GNSS solution, no RTK fix), correction age 0, and
`position_review_required` false. Since October 16 only an explicit position conflict holds a
map. All 1,232 trial images match the October source manifest by name and SHA-256.

## Publish

Job `aug7-bnorth-publish-1222` (UID `b4319f60-db60-46d7-beb4-f5d3faff3318`), Pod
`aug7-bnorth-publish-1222-tr54b` (UID `01b7c057-6165-47e4-88cb-9b3563411041`) on
`cph-dgx-node7.humboldt.edu`, in the production `ihv-map-dagster` image. It ran from 16:12:56
to 16:26:13 UTC. [publish_new.py](publish_new.py) wrote [publish-job.yaml](publish-job.yaml)
and [publish-script.sh](publish-script.sh). Final specs: [Job](publish-job-final.yaml),
[Pod](publish-pod-final.yaml).

1. Checks: the trial outputs exist, the COG key is absent, and `derivatives/odm/` is empty. The
   October checkpoint held 3,651 objects and 39,914,160,424 bytes.
2. COG: 21,770 × 33,098 px, 10,815,976,452 bytes, with the production options.
3. Trial outputs and source evidence to `derivatives/odm/`: 13 trial files, and the RTK summary
   and source manifest copied from the October checkpoint.
4. Upload of `odm_orthophoto.cog.tif`: stored size equals local size, and the public read-back
   gives 21,770 × 33,098 px. The checkpoint still held 3,651 objects and 39,914,160,424 bytes.
   The script printed "published".

The script only adds objects. It stops if the COG key or the `derivatives/odm/` folder already
exists.

## Checks after the publish

- TiTiler through the map host: `/cog/info` 200 in 0.93 s, 21,770 × 33,098 px, bands labeled
  Red, Green, NIR, RedEdge, as on the published June 12 B North map. The NDVI tile at zoom 19
  in the middle of the block, with the map UI parameters, gave 200 and 125,235 bytes (June 12:
  119,408 bytes) and shows the vine rows.
- Registration dry run: [register_new.py](register_new.py) in `dry` mode passed. The live
  catalog has no row for either dataset. `bind_published_rtk_summary` reads the summary and
  manifest from `derivatives/odm/` with no position hold. `review_cog_coverage` passed, with B
  North 99.98% valid on its sampled grid. The registration would add the source set and the
  derived COG. The map is 163 × 250 m, so the map UI shows it.
- Shift against the published June 12 map: [shift_check.py](shift_check.py) gave (0, 0) at 2 m
  with a weak peak, and (1.0 m east, 0.5 m north) at 0.5 m with a peak of noise level. Its
  phase correlation applies one shared mask, and the mask edge favours a zero shift. The masked
  NCC search [shift_ncc.py](shift_ncc.py) scores each shift on the pixels valid in both maps
  ([output](shift-ncc.out)). It finds one peak at 1.0 m east and 0.5 m north (NCC 0.178,
  against 0.050 at zero), and no second peak within 8 m. So the August map sits about 1.1 m
  from the June map. With single-point GNSS on every photo, an offset of this size is normal.
  The June records hold no RTK summary, so we cannot tell which map is closer to true.

## Rotation prior sign

Commit `d211c51ac` fixed a sign fault in `ihv_rotation_prior.py`: the prior held each camera at
the transpose of its tag rotation. A nadir rotation equals its transpose, and for a camera near
nadir the two differ by about twice its tilt. The sampled B North shots have a gimbal pitch of
−90.0° and −89.9°, so the difference is 0.2° or less, well inside the 2° prior. The gates above
also measure the published map itself. So the fault does not change this map.
[gimbal tags](../aug7-full-source-trial-1220/README.md#cause-odm-double-counts-the-dji-gimbal-roll),
[oblique trials](../catalog-quality-1222/README.md#oblique-trials)

## Registration

Wait: our confirmation in this session. The live write registers the source set and the derived
COG, then adds the boundary coverage to the derived record and its STAC item:

```sh
cd tmp/tasks/map/aug7-best-check-1222
{ echo 'PLAN_JSON = r"""'; cat production-plan.json; echo '"""'; } > "$SCRATCH/plan_prefix.py"
cat "$SCRATCH/plan_prefix.py" register_new.py | kubectl -n ihv-cenic exec -i \
  deploy/map-dagster-webserver -c webserver -- sh -c 'cd /workspace && python3 - write'
```

The dry run ran in the webserver Pod `map-dagster-webserver-8867cf8bd-zdghr`. Dagster moves to
a newer image on December 22, so we run the same command with `dry` in place of `write` first,
and write only if its result matches.

## Pods

- `aug7-plan-read-1222` (UID `bcd3c635-cb22-4111-be00-ec8d2f024409`): we saved its
  [spec](aug7-plan-read-1222-pod-final.yaml) and deleted it on December 22. Its claim stays.
- `aug7-best-check-1222` (UID `c5c69679-b084-41d1-8b7b-fddfa049d7c9`): we saved its
  [spec](aug7-best-check-1222-pod-final.yaml). It ran the shift checks. We deleted it at 16:40
  UTC on December 22, and its claim `map-direct-odm-scratch-west-v1` stays.
