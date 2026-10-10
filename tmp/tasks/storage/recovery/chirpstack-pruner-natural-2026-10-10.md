# ChirpStack natural retention checkpoint

Date: 2026-10-10

## Result and limit

All three installed backup wrappers and both timestamp pruners match the maintained bytes. The
two pruners retain mode 0700 and owner UID 503. Their schedules remain unchanged.

One pre-schedule read at 07:56 UTC and one post-schedule read at 08:26 UTC bound this check.
The archive and core LaunchAgents each advanced by one run and completed with exit zero. Their
new success receipts completed at 08:06:41 UTC and 08:10:09 UTC.

The service-state LaunchAgent advanced from 10 to 11 runs and remains running as PID 90322. Its
receipt still belongs to October 9. Its displayed last exit code belongs to that earlier run.
The current natural retention gate therefore remains open. The full gate check refuses
qualification on the running state.

All 35 earlier encrypted files retain their paths, sizes, modes, and modification times. Five
new encrypted files are visible with mode 0600. The five October 3 files remain present. The
log's five-file removal and zero West versions refer to the earlier October 9 run. They provide
no new execution proof for the deployed timestamp fixes.

## Remaining work

At a later bounded checkpoint, require the current service-state receipt, terminal exit, and
new local and West retention output. Verify exact eligible-file removal and retained current
files. Preserve the separate aged regional deletion, escrow, alert delivery, original client
continuity, and application outage gates. No immediate retry is required.

## Evidence and ownership

Studio access used the saved Teleport connection and a freshly read IPv4 source binding. Both
SSH reads completed within their 55-second client limits. No manual backup, prune, service
restart, or node investigation ran. Other VPN settings remain unchanged.

The record and its TODO and changelog references are the only repository changes in this
checkpoint. The existing backup guides remain accurate. A supplemental immutable baseline
excludes the three other completed slices.

Scratch evidence: `/tmp/ihv-chirpstack-pruner-natural-20261010/`. It contains both source
snapshots, program hashes, connection receipts, the fail-closed gate check, and the pending
state verification. Repository lint and focused Markdown and prose checks pass. Semantic review
is not required for this read-only checkpoint with unchanged recovery gates.
