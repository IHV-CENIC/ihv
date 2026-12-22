# ChirpStack service-state backup race, December 21

At 10:37 UTC on December 21, Prometheus showed the critical `IHVMacWatchdogCheckFailing` alert,
and both ChirpStack archive dead-man CronJobs failed. The Mac Studio watchdog reported
`failedChecks: ["service-state-backup"]`.

## Failure

The Mac Studio job `com.ihv.chirpstack-service-state-backup` runs at 01:20 Pacific time. On
December 21 it captured Redis at 09:20:05 UTC and then failed on the primary Mosquitto broker
at 09:20:22 UTC. No `mosquitto-20261221*` file exists. The log ends with:

```text
Source persistence file changed during capture.
Encrypted ChirpStack service-state backup failed with exit code 1.
Encrypted ChirpStack service-state backup failed with exit code 1.
```

[Log tail](mac-backup-log-tail.txt), [state file](mac-backup-state.json), and
[counts](mac-backup-counts.txt). The second failure line comes from the outer process that
holds the lock.

## Cause

`capture_file` hashes the source file, reads it through `age`, and hashes it again. A different
hash fails the whole run. The primary broker config has `autosave_on_changes true` and
`autosave_interval 60`, so the broker saves after every 60 changes. Its encrypted file grew
from 1.39 GB on December 14 to 1.46 GB on December 20, about 11 MB a day. A save that lands
during the long read changes the hash. The log shows this failure 3 times in about 82 runs, and
nothing retried it. The alert then stays until the next daily run.

The log lines have no time, so we found the failed day only from the state file.

## Change

- `capture_file` reads the source up to three times. After a changed hash it removes the
  partial file, logs the time, source, container, and read number, and waits 10 seconds. Both
  Redis and Mosquitto rename a complete file into place for each save, so a later read gets a
  whole snapshot. The hash check stays.
- The run logs its UTC start time, and the failure line has its UTC time.
- Two tests stub one Mosquitto capture. One changes the hash on the first read and passes on
  the second. The other changes it on all three reads and records a failure with no partial
  file.

The Mac Studio still runs the old script. The deploy waits for our approval. Until the next
natural run at 09:20 UTC on December 22, the watchdog alert stays firing. A manual run now
would also prune the local and West copies by their retention rules, so it needs our approval
too.

## Deploy

With our approval we installed the change on the Mac Studio at 00:24 UTC on December 22, with
the receipt writer it needs. We did not start a manual run. The scheduled run at 09:20 UTC is
the first run of the retry. [Deploy](../mac-deploy-1221/README.md)
