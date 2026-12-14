# Reorganization follow-ups (December 12)

The fifth simplify pass left items that waited on our decisions. On December 12 we chose:

- Rename `GIS/` to `gis/` and `yolo/` to `vision/`.
- Keep the name `splat/`.
- Clear the live deploys that the waiting moves need.
- Teach the file-move tool the edits we made by hand.

The four deletion candidates in the [simplify plan](../simplify-pass-1212/README.md) stay as
they are. They still need a decision.

Registry image names do not change with a folder rename. Each renamed folder gets a note in the
docs, so the teams that use the old path can find the new one.

## Steps

1. [x] Teach the file-move tool the edits we made by hand.
2. [x] Rename `GIS/` to `gis/` and `tests/GIS/` to `tests/gis/`.
3. [x] Rename `yolo/` to `vision/` and `tests/yolo/` to `tests/vision/`.
4. [x] Split `ingestion/dagster/`. `dagster.yaml` names `dagster_defs` and
       `dagster_report_queue` by module path, so the move applies it live.
5. [x] Split `storage/recovery/`. The ODM state and CVAT backend backup CronJobs run their
       modules by path, so the move applies them live.
6. [x] Move the weather.gov collector to `sensors/thingsboard/weather_gov/` and pin its image.
7. [x] Remove the Dagster `map/postgres/__init__.py` touch with the next Dagster deploy.

## Step 1: file-move tool

In the simplify pass we made these edits by hand after each move:

- import aliases that kept an old module name, and import lines with a `noqa` comment
- test paths relative to `tests/`, and bare file names in docs and docstrings
- `COPY` destinations that mirror the repository layout
- sibling reads through `Path(__file__).with_name(...)`
- files that are not Python, and whole-folder moves
- a second rewrite when an old module name became a package name

`dev.tools.move_paths` replaces `dev.tools.move_python_modules` and does each of these edits.
Each rule finds its matches in the original text, and a span that one rule changes is closed to
the other rules. This removes the second rewrite for every rule.

Two replays checked the tool against real moves:

- **Slice 23 (ODM split), replayed on its parent commit.** The tool renamed the aliases, turned
  `import a.old as old` into a `from` import, and followed the wrapped `with_name` read. It
  made the same code edits that we made by hand. The other differences were the new
  `area_names.py` module, prose that we rewrote, one alias name choice, and line wrapping.
- **`GIS/` to `gis/` and `tests/GIS/` to `tests/gis/`, on the current main.** The tool rewrote
  110 files in about 11 seconds and renamed both folders on this case-insensitive disk. It left
  the word GIS in prose unchanged. It printed 12 `check` lines, such as `"GIS"` in the Ruff
  `src` list in `pyproject.toml`.

The replays found two bugs, and tests now cover both. The tool removed the `as` part of an
explicit re-export such as `name as name`. It also treated a folder whose tracked files all
moved into a subfolder of itself as a moved folder.

A dry run of the `yolo/` rename printed 32 `check` lines. Most were test paths that code joins
from string parts, such as `REPO_ROOT / "yolo" / "k8s" / "x.yaml"`. The tool now rewrites a run
of two or more joined parts as one path. One part alone stays, because `"yolo"` is also a
notebook profile name. The tool also skips its own code and tests, because their example moves
name `GIS/` and `yolo/`. The dry runs now print 6 `check` lines for `GIS/` and 9 for `yolo/`.

## Backup runs on a3bd0770, December 14

All six CVAT and ODM backup runs on alert-audit-backup `a3bd0770` succeeded. Job YAML and Pod
logs are in [backup-runs-1214](backup-runs-1214/). The Pod log of the CVAT backend East run was
gone before we saved it, so only its Job status stays.

| Job                                   | Start (UTC) | End (UTC) |
| ------------------------------------- | ----------- | --------- |
| direct-odm-state-backup-east-29953711 | 04:31:00    | 04:32:18  |
| cvat-backend-backup-west-29953807     | 06:07:00    | 06:07:27  |
| cvat-backend-backup-central-29953817  | 06:17:00    | 06:17:35  |
| cvat-backend-backup-east-29953827     | 06:27:00    | 06:27:22  |
| cvat-coordinated-backup-east-29953847 | 06:47:00    | 07:11:36  |
| direct-odm-state-backup-s3-29953991   | 09:11:00    | 09:11:57  |

The S3 run wrote 158 files and 35,980,729 bytes to `IHV/BACKUPS/direct-odm-state/v1/`.
