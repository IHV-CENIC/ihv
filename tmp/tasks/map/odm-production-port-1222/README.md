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

## Answers of December 22

The repository analysis session relayed our answers on December 22.

1. **Image: (a).** Every direct ODM Job, metadata and processor, runs on one pinned `ihv-odm`
   digest. The rotation prior stays off unless a set turns it on.
2. **When the recipe runs: (b) for now.** The recipe is the default for nadir M3M multispectral
   sets. An oblique set gets it only after the
   [oblique trials](../catalog-quality-1222/README.md#oblique-trials) show consistent ortho
   quality.
3. **Heading offset: (b).** Production measures the offset and applies it. A set whose
   correction is not straightforward gets a review flag and no automatic offset.
4. **Pose gate.** We have no explicit answer. The design keeps the gate as we recommended, and
   we confirm it with the next review.

### Nadir test

A set is nadir when the median `GimbalPitchDegree` of its band images is −80° or lower. Our
nadir sets fly at −90°, and the oblique trial sets at −60° and −45°.

### Process flow of a recipe set

1. The metadata Job runs the dataset stage on `ihv-odm`, as every set does after answer 1.
2. A measurement pass runs the opensfm stage with the production options: incremental SfM and
   no prior. This is the pass that the catalog survey measured on the published sets, so the
   limits below apply to it.
3. The heading check fits reconstructed minus tag heading against capture time, from the
   `utc_time` of `images.json`, as the
   [time-line gate](../catalog-pose-trial-1221/README.md#time-line-gate) does. It writes
   `heading-check.json` with each test and its value.
4. A set that fails a test ends the Job with a review failure before any change to
   `images.json`. The direct batch retries a failed entry only with an operator token and
   reason, so the flag stays until our review.
5. A straightforward set gets the median offset in `images.json` through `heading_offset.py`.
   The opensfm stage then runs again from an empty `opensfm` folder with
   `--sfm-algorithm triangulation` and `IHV_OPENSFM_CONFIG`
   (`triangulation_min_ray_angle: 3.0`, `triangulation_threshold: 0.06`,
   `ihv_rotation_prior_sd_degrees: 2`).
6. `pose_gate.py` tests that reconstruction. A failed gate ends the Job before the dense stage.
7. The dense stages resume at openmvs, and the Job fails if ODM rewrites the sparse files.

### Limits of a straightforward correction

The [drift timeline](../catalog-pose-trial-1221/README.md#when-the-drift-occurs) fits 151
surveyed sets: 136 have no drift or broken flag, 6 drift, and 9 have broken poses. The limits
sit above 95% of the 136 sets and below the drifting and broken sets where a test separates
them.

| Test                                     | Limit          | 136 sets, 95th percentile (max) | Drifting sets | Broken sets  |
| ---------------------------------------- | -------------- | ------------------------------- | ------------- | ------------ |
| Change along the time line               | 3.0° or less   | 2.1° (3.0°)                     | 3.2° to 22.1° | 1.7° or more |
| Cameras more than 10° off the line       | 5% or less     | 1% (18%)                        | 0% to 15%     | 22% or more  |
| RMS about the line                       | 2.0° or less   | 1.8° (3.4°)                     | 1.0° to 3.2°  | 0.6° or more |
| Size of the median offset                | 3.0° or less   | 1.95° (4.65°)                   | 2.5° to 22.5° | 0.8° or more |
| RMS drop when heading terms join the fit | less than 0.5° | 0.1° or less on 6 clean fits    | 0.0° to 0.6°  |              |
| Band images in the reconstruction        | 95% or more    | gate limit                      |               |              |

- The change limit is the 3° rule that the timeline already uses to name a drifting set.
- The outlier limit separates the broken sets. The two sets above 5% among the 136 are the Big
  2026-07-27 joint set (18%) and Cd 2025-12-17 `_014` (16%). The regeneration list has the
  first, and the survey found broken cameras in the second.
- The RMS limit flags only the same two sets among the 136 (3.4° and 2.5°).
- The offset limit flags H2 2025-08-28 `_004` (4.4°, flat) and the Big joint set (4.7°). The
  survey lists `_004` as an offset set. No flat set with an offset above 3° has a trial yet, so
  these sets get the review flag until one shows that the measured offset holds.
- The heading terms (sin h, cos h, sin 2h, cos 2h) test for a different offset on each flight
  direction. A mapping mission flies its lines in alternate directions, so a line-dependent
  offset shows as a heading term. Only the
  [drift fits](../catalog-pose-trial-1221/README.md#drift-within-a-flight) have this measure,
  for 15 sets, so the limit leaves a margin over the clean maximum of 0.1°.

The heading check also tests the image database before these limits. Each `images.json` yaw
must be within 0.1° of the gimbal heading of its tags. The dataset stage of `ihv-odm` writes
the gimbal heading, and stock ODM writes the flight yaw. A metadata cache of stock ODM would
give the offset a wrong base, so the check gives it the review flag. We did not raise
`ORIENTATION_PREFLIGHT_VERSION` to make the caches stale, because the RTK registration binds
only the current version and the held B North registration would lose its summaries.

The H2 2025-08-29 trials showed that the survey median of a drifting set can be 4.4° from the
true heading on a small plot. These limits flag every set of that kind, so the automatic path
covers only flat sets with a small offset.

## Work after the choice

1. Add `pose_gate.py` with a new `--heading-check` command (measurement and limits) and
   `heading_offset.py` to `ingestion/odm/image/`, with tests. In the same change, point
   `gen_catalog_trial.py` at the new paths so only one copy exists. The rendered trial
   manifests stay unchanged, because they are records with embedded copies.
2. Copy the two scripts into the `ihv-odm` image, as
   `ingestion/deploy/odm/k8s/Dockerfile.odm-layer` copies `patch_odm.py`, and publish it.
3. Pin that digest as `DIRECT_ODM_PROCESS_IMAGE`, which the metadata Job also uses, and add it
   to the image pin report.
4. Render the recipe in the process script of M3M multispectral sets: the nadir test, the
   measurement pass, the heading check, the offset, the triangulation pass, the gate, and the
   sparse checksum. An optional `pose_recipe` field of the approved entry turns the recipe on
   for an oblique set or off for a nadir set after our review.
5. Extend `test_batch_jobs.py` and `test_batch_retries.py` for the image and the recipe.
6. Roll out the Dagster image with the new code, after we coordinate the restart.
7. Qualify on one small nadir set through Dagster before the first production use. The run
   waits for our approval.

## Progress

- Step 1 is in commit `3f11b7dbe`.
- Step 2: we canceled the first build of December 22, job 213561, because we added the image
  database test to the heading check after it started. Job 213575 of pipeline 99567 built
  commit `e536de24a` and published
  `ihv-odm@sha256:0e719caf1388dfa416c27806c0f32227e86c7569e809f4abcd62f17ffb82022f` at 22:45
  UTC.
- Step 3: `DIRECT_ODM_PROCESS_IMAGE` in `ingestion/odm/direct/batch_process_job.py` pins that
  digest, so the metadata Job and each processor run it. The image pin report lists it.
- Step 4: `ingestion/odm/direct/pose_recipe.py` renders the recipe for a multispectral
  processor on prepared metadata. An orthophoto recovery entry reuses its reconstruction, so it
  runs no recipe, and `pose_recipe: on` is refused there. A retry puts `images.tags.json` back
  as `images.json` before the measurement pass, so the offset applies once. Exit 90 is a failed
  gate, 91 a heading check that needs review, and 92 dense stages that changed the sparse
  files. The processor Job has `backoffLimit: 0`, and only we start a retry, so a review stop
  runs once.
- Step 5: `tests/ingestion/odm/direct/test_pose_recipe.py` runs the rendered steps with a
  stand-in `python3` and checks the processor script order. The metadata admission test now
  expects the `ihv-odm` image. 809 tests of `tests/ingestion/odm` pass.
- Steps 6 and 7 wait for our approval: the Dagster image rollout after we coordinate the
  restart, and one small nadir qualification set.
