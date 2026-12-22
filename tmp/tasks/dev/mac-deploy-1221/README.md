# Mac Studio deploy, December 22

We approved the Mac Studio deploy of two changes. Times are UTC.

- `976e06b28`: the `IHV-UPLOAD` bisync logs the start, end, and length of each run, and
  rclone's stats every 10 minutes.
  [Check](../alert-check-1220-1414/README.md#chirpstack-archive-dead-man)
- `db4b40542`: the service-state backup reads a changed source up to three times. It needs
  `5dc08481f`, which moved its receipts to `write-chirpstack-backup-state.py`. That helper was
  not on the Mac. [Record](../service-state-backup-race-1221/README.md)

## Before

The Mac Studio clone was at `7385ee034`, with no local change. The installed bisync runner
matched `46fa44ec5`, and the installed service-state runner matched `6cd1ea0b7`. A hash check
of every payload file found three changes: the two runners and the missing helper. The bisync
agent file and its payload modules matched, and the two prune scripts matched. The Mac runs the
ChirpStack database backups from older runners, `run-chirpstack-archive-backup.sh` and
`run-chirpstack-core-backup.sh`, so `5dc08481f` does not touch them.

## Install

[deploy.sh](deploy.sh) stops if any of four agents runs, backs up each replaced file to
`~/.local/share/ihv/backups/reinstall-20261222-bisync-state`, runs
`storage/macos/install.sh --only-upload-bisync`, and copies the service-state runner and helper
with mode `0700`, as the
[runbook](../../../../storage/recovery/protection/chirpstack-service-state-backup.md) asks.

The first attempt at 00:19 stopped before any change, because a scheduled bisync run was
active. [Log](deploy-attempt1-bisync-running.log) The second attempt ran at 00:24:15, after
that run ended. [Log](deploy.log)

| Check                          | Result                 |
| ------------------------------ | ---------------------- |
| Five installed files and clone | Same SHA-256           |
| Both agent files               | Unchanged              |
| Both runners                   | `bash -n` passes       |
| Receipt writer                 | `--help` starts        |
| Bisync agent                   | Loaded, interval 900 s |

## After

A bisync run started by `launchctl kickstart` at 00:24:49 logged
`IHV-UPLOAD bisync started at 20261222T002449Z.`, one rclone `NOTICE` stats line, and
`completed at 20261222T002922Z, 273 s after its start`. It exited 0. [Log](bisync-check.log)

We did not start the service-state backup, because a run also prunes the local and West copies
by their retention rules. The scheduled run at 09:20 UTC on December 22 is its first run, and
its pass clears the critical `IHVMacWatchdogCheckFailing` alert.
