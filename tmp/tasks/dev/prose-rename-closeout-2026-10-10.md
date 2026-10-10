# Explicit prose rename closeout

Date: 2026-10-10

## Scope and result

Explicit `--rename OLD=NEW` mappings now skip automatic unstaged rename inference. The checker
still discovers staged renames through Git. Calls without explicit mappings still infer
ordinary unstaged renames. Scoring, result fields, thresholds, and exit codes remain unchanged
for mapped files and ordinary rename calls.

Supply all unstaged rename mappings in an explicit call. Other new files receive no inferred
baseline. Their current score must meet the threshold.

The patch changes one internal discovery option. It keeps rename policy in the checker and adds
no caller workaround or separate module. The existing command remains the seam. Removing the
checker would return Git discovery and score comparison work to its callers. The vendor note
records the local patch and its update check.

## Verification

- The 62-document regression failed against the recorded original checker when it entered
  pairwise inference. It passes with the patch and rejects any pairwise comparison.
- All six focused tests pass. They cover mapped legacy scores, both regression paths, ordinary
  unstaged discovery, staged discovery, and unmapped new prose.
- Three real CLI comparisons produce byte-identical JSON before and after the patch. They cover
  eight explicit moves, one ordinary unstaged move, and one staged move.
- Fixture index bytes remain unchanged. No check stages repository files.
- Focused Ruff lint and formatting checks pass.

`direnv exec . make lint build test` passes. It includes 4806 main Python tests, 148 isolated
Dagster tests, the frontend build, type checks, lint, and prose checks. The 38 documented skips
remain unchanged. Both review axes report no blockers. Their tracker and record follow-ups are
resolved in the final closeout. The final record uses the `dev` task-owner folder.

## Ownership and evidence

Owned files: the checker, vendor note, `tests/test_prose_rename.py`, TODO, changelog, and this
record. The immutable baseline excludes all prior changes and CVAT work. No installed skill was
modified.

Scratch evidence: `/tmp/ihv-prose-rename-closeout-20261010/`. It contains the baseline, red
failure, focused result, and exact CLI output comparisons.
