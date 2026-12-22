# Production port of the ihv-odm pose recipe, December 22

This plan scopes item "Put the DJI roll fix, the OPK frame fix with the 2° rotation prior, and
the triangulation setting into the production direct ODM path" in
[map/TODO.md](../../../../map/TODO.md). We read the code only. No edit is made until we choose
the scope below.

## Production today

- [batch_process_job.py](../../../../ingestion/odm/direct/batch_process_job.py) runs every
  processor Job on the stock `opendronemap/odm:3.6.2` image (`DIRECT_ODM_PROCESS_IMAGE`).
  `_odm_options` chooses the options by asset class only, and production runs incremental SfM.
- [metadata_job.py](../../../../ingestion/odm/direct/metadata_job.py) runs the dataset stage on
  the same image with the same options. That stage writes `images.json`, where the DJI roll and
  OPK frame faults live.
- [fullres_cog_jobs.py](../../../../ingestion/odm/direct/fullres_cog_jobs.py) also uses the
  stock image, but its COG stage does not read poses.
- [batch_process_scripts.py](../../../../ingestion/odm/direct/batch_process_scripts.py) renders
  the process script. It has no pose gate and no sparse checksum step.
- The `ihv-odm` layer image ([README](../../../../ingestion/odm/image/README.md)) holds the
  roll fix, the frame fix, `IHV_OPENSFM_CONFIG`, and the rotation prior with the sign fix of
  `d211c51ac`. The prior is off unless the OpenSfM config sets `ihv_rotation_prior_sd_degrees`
  above 0. No production file pins its digest yet.

## The trial recipe

The [trial record](../catalog-pose-trial-1221/README.md#recipe) keeps three scripts. They are
untracked there, so the port adds them to the repository.

- `gen_catalog_trial.py` runs ODM in `ihv-odm` to the end of the opensfm stage with
  `--sfm-algorithm triangulation`. `IHV_OPENSFM_CONFIG` adds
  `triangulation_min_ray_angle: 3.0`, `triangulation_threshold: 0.06`, and
  `ihv_rotation_prior_sd_degrees: 2`.
- `pose_gate.py` then compares the cameras with the DJI tags. A failed gate ends the Job before
  the dense stage ([time-line gate](../catalog-pose-trial-1221/README.md#time-line-gate)).
- `heading_offset.py` turns the headings of a set whose tags drift, after the dataset stage
  ([offset trial](../catalog-pose-trial-1221/README.md#offset-trial)).

This recipe made the published H2, Cd, Ca-Cc, B North, and Big July 27 replacements.

## Decisions

1. **Image.** (a) Every direct ODM Job, metadata and processor, runs on a pinned `ihv-odm`.
   With the prior off, this changes only the stored OPK priors, and the reach check found that
   incremental SfM picks the same pairs with them. (b) Only Jobs that use the recipe run on
   `ihv-odm`.
2. **When the recipe runs.** (a) A per-set field in the approved batch entry turns it on. (b)
   It is the default for nadir M3M multispectral sets. (c) It is the default for every M3M set.
3. **Heading offset** (the wait of the regeneration item). (a) The approved entry carries a
   per-set offset from the catalog survey. (b) Production runs a sparse pass, measures the
   drift, and applies the offset. (c) Production applies no offset, and drifting sets go
   through trials.
4. **Pose gate.** The recipe runs `pose_gate.py` before the dense stage and fails the Job on a
   gate failure, as the trials do.

Our recommendation: 1(a), 2(a), 3(a), and 4. The fixes reach every set through one pinned
image, and the recipe stays an explicit choice for each set with a recorded offset. The gate
stops a bad sparse model before the dense stage, which took 7.5 hours on the Big July 27 set.

## Work after the choice

1. Pin the `ihv-odm` digest in `batch_process_job.py` and add it to the image pin report.
2. Add the recipe fields to the batch entry contract, and render the recipe options,
   `IHV_OPENSFM_CONFIG`, the offset step, the gate, and the sparse checksum in the process
   script.
3. Add `pose_gate.py` and `heading_offset.py` to `ingestion/odm/image/`, with tests. In the
   same change, point `gen_catalog_trial.py` at the new paths so only one copy exists. The
   rendered trial manifests stay unchanged, because they are records with embedded copies.
4. Copy both scripts into the `ihv-odm` image, as
   `ingestion/deploy/odm/k8s/Dockerfile.odm-layer` copies `patch_odm.py`. Then the pinned
   digest carries the gate code, and the process script calls it by path with no embedded
   Python.
5. Extend `test_batch_jobs.py` and `test_batch_retries.py` for the image and the recipe.
6. Qualify on one small nadir set through Dagster before the first production use.
