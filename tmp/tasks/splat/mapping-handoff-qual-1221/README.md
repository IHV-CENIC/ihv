# COLMAP mapping handoff qualification, December 21

This record qualifies the timed COLMAP mapper and its handoff on NRP. It belongs to the
`splat/TODO.md` item "Wire `incremental_mapping_budget` into the COLMAP mapping phase."

## Plan

1. A prep Job copies the 527 frames of the B North July 13 uncapped 2 fps set into a new
   workspace and records their hashes.
2. Attempt 1 runs the mapper with a short budget. The runner must stop `colmap mapper`, copy
   the best snapshot to `mapping-handoff/attempt-1`, and end with exit 4.
3. Attempt 2 must find the handoff and log `Resuming COLMAP mapping from`.
4. An inspect Job reads the result.

`make_jobs.py` writes the Job manifests. The orchestration script waits for the image publish,
then runs the Jobs one at a time and saves each log, UID, and final Job and Pod YAML here.

## Image

The first publish of commit `00f9d12c1` failed in pipeline 99168, because the image context did
not stage `splat/scripts/colmap_mapping_handoff.py` (`publish-colmap-99168-failed.log`). Commit
`858542b9b` added it. Pipeline 99173 published
`colmap-runner@sha256:93ebae463c6a20cc1477bd617aa77c03c646c6ad5246666662b340491f5e52db`
(`publish-colmap-99173.log`).

## Prep v1 failed

The v1 prep ran `cd` into the symlinked images folder and wrote the hash list to
`../frames.sha256`. The shell resolved `..` through the symlink target. So the Job wrote a new
53,701-byte file
`/workspace/video-splat-b-north-20260713-uncapped2fps-v1/dataset/input/frames.sha256` in the
kept source workspace, at 10:07:48 UTC. The folder modification time equals the file creation
time, so the Job replaced no file. The file stays until we approve its removal. The v1 evidence
is in the `v1-failed-*` files.

The v2 prep uses absolute paths and the new workspace
`/workspace/splat-mapping-handoff-qual-20261221-v2`. It passed with 527 frames and 325
registered images in the analyzer (`prep.log`, Job UID `f428c22d-0396-419b-bf85-7ed1edf8ce3f`).

## Attempt 1 failed to publish

Attempt 1 (`splat-mapping-mapping-handoff-qual-20261221-24e82676`) ran the mapper for at most
526 seconds. The runner stopped it at that time (`MAPPER_TIMEOUT stopped after 526 s`). The
publish then failed:

```text
OSError: [Errno 22] Invalid argument: PosixPath('/workspace/splat-mapping-handoff-qual-20261221-v2/checkpoints/mapping-handoff/attempt-1')
```

`rename_new_path` calls `renameat2` with `RENAME_NOREPLACE`. The CephFS kernel client rejects
every rename flag with EINVAL. The container ended with exit 1, not 4, so the Job failed with
`BackoffLimitExceeded` and not through its Pod failure policy for exit 4.

Attempt 2 found no handoff, so it started a new mapping. Only attempt 1 has the 600-second
budget, and attempt 2 keeps the budget of the 8-hour deadline. So attempt 2 tests the normal
finish path of the timed mapper.

## Fix

The helper now falls back on EINVAL, ENOSYS, or ENOTSUP. A file gets a hard link at the new
name, then the staged name is removed. A folder gets an empty directory at the new name, then
`os.rename` replaces that empty claim. Both claims fail with EEXIST at a used name. `publish`
numbers the next attempt past every `attempt-N` name, so an empty claim from a stopped publish
does not block the next one.

## Run v3 with the fixed image

Commit `bc6422c6d` published
`colmap-runner@sha256:1e4c2e102c73731a77508c34d47a11e3da7ef31ba4a49a5228287d17fdf1fb31` in
pipeline 99179. The v3 run uses the workspace
`/workspace/splat-mapping-handoff-qual-20261221-v3` and the identity
`mappinghandoffqual20261221v3`, so its Job names do not collide with v2. Its files are in the
untracked `v3/` folder.

| Step      | Job                                                    | Result                                                                                                    |
| --------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| Prep      | `splat-mapping-handoff-prep-1221-v3`                   | 527 frames and 325 registered images in the analyzer, done at 10:49:02 UTC                                |
| Attempt 1 | `splat-mapping-mapping-handoff-qual-20261221-e4ec3ca2` | Mapper budget 534 s, stopped at 534 s, handoff `attempt-1` with 164 registered images, exit 4 at 10:59:48 |
| Attempt 2 | `splat-mapping-mapping-handoff-qual-20261221-84ca9cc6` | Logged `Resuming COLMAP mapping from .../mapping-handoff/attempt-1` at 11:00:08 UTC                       |

Attempt 1 ended through the Job's Pod failure policy for exit 4 (`Failed:PodFailurePolicy`), so
both gates of the plan pass. Its Job UID is `5eaddfa2-d347-46b8-99b4-697209d21c44`, and attempt
2 has `43385122-066b-4fe4-be1c-dfd50c986b91`. The budget is 600 seconds less the staging time,
so v3 got 534 seconds and v2 got 526.

## Next

Let attempt 2 finish with the full budget, then read the inspect Job. The resumed model must
keep the 164 images of the handoff and register more.
