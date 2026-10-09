# Documentation cleanup, October 9, 2026

## Scope

Move 62 task records from map, storage, sensor, and vision folders into `tmp/tasks/`. Keep
current project guides with their owners. Add a Dagster guide for reusable configuration and
storage behavior. Keep the actively edited TimescaleDB handoff and backlog closeout records in
place until their owners finish the current work.

The moved records keep their command and data blocks. Their prose retains facts, results,
limitations, and open gates. Changes cover link paths, document citations, punctuation, and
Markdown formatting. No executable source moves into `tmp/`.

## Verification

The record comparison passed for all 62 moves. It compares command and data blocks exactly. The
prose comparison permits only link paths, document citations, whitespace, and punctuation. The
local link sweep found 626 existing targets and no new missing targets.

The installer ownership tests passed all four tests after two documentation paths changed.
Markdown, format, and prose checks cover moved records and their guides. Validation uses an
isolated Git index with the recorded renames. The real Git index remains unchanged.

`make lint` passed with that isolated index. It includes format, Markdown, source lint,
configuration checks, type checks, and prose checks. The final task-status and review records
received focused format, Markdown, and prose checks after the aggregate run.

## Review

### Standards

No confirmed blockers. One placement follow-up covers the active backlog closeout record. The
baseline status lists it as an existing untracked file. The baseline content copy omitted that
file, so the review patch presents its whole body as an addition. This slice rebased its
document references; it did not create that record. Its current owner retains the active work.

### Intent

No blockers. One follow-up covers relocation of the active storage records at closeout. The
maintained Dagster guide and task-document policy satisfy the requested distinction between
project guidance and task history.

Review totals: Standards has one follow-up and no blockers; Intent has one follow-up and no
blockers. Both axes identify deferred record placement as their remaining concern.

## Follow-ups

Move the active TimescaleDB and backlog closeout records after their owners finish the current
work. Update their inbound and outbound references.

The archived changelog has 63 pre-existing links to retired files. Reconcile these separately
without restoring retired code or changing the dated history.

Automatic prose rename inference compared every new task record with every deleted source.
Explicit rename mappings are applied afterward. Change this order to avoid the repeated work.
Keep ordinary unstaged rename discovery and baseline scoring. These follow-ups are in
[TODO.md](../../TODO.md#cleanup-and-recovery).
