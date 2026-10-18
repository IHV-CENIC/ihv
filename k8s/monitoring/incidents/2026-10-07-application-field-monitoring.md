# October 7 application and field freshness monitoring

The October 2 audit found two false healthy results. Ready Dagster Pods did not prove
application access to its database. A recent generic Influx point did not prove active-field
telemetry. The new checks retain the existing schedules and age limits.

## Dagster application reads

The maintained run-Pod health entrypoint now also checks the internal GraphQL endpoint. Its
read-only query selects the application version, one persisted run, and the configured
`map_ingestion` repository. The persisted-run query uses Dagster's existing database identity.
An empty run table can pass a successful read. HTTP 500, GraphQL errors, failed result unions,
invalid JSON, missing storage results, and an unavailable repository fail the check.

The request has a 15-second timeout and a 1 MiB response limit. Errors omit server payloads and
connection details. The check starts no runs and changes no database rows. Launcher checks,
projected-token checks, obsolete-invocation handling, and the failure wrapper retain their
existing behavior. The health check does not test new-run execution or daemon progress.

Only the scheduled health CronJob received the new operations image:

`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:72f19ba34353d6ead6c3b1ced0e55118cc9f4ffb5e4c16850d7760dc99e111d2`

A direct probe of the maintained entrypoint passed at 00:45:17 UTC on October 8, or 17:45:17
Pacific on October 7. It checked launcher Pods and then completed the persisted-run and
repository checks. Its Job had no notification path.

The natural scheduled Job `map-dagster-run-pod-health-29857010` completed at 00:50:17 UTC on
the same image. Its launcher and application checks passed at 00:50:13 UTC.

## Active field timestamps

The IHV bucket now requires 105 source fields across all 25 active LoRaWAN devices. A fixed
roster identifies devices by DevEUI. Required fields reuse the verified notebook measurement
contracts. The pressure and UV sources use their existing reviewed decoder contracts. Missing
devices remain required even when query discovery returns no rows. The inactive RAK prototype
and out-of-scope EM300-DI remain excluded.

The query selects approved measurement names and the `value` field. It groups timestamps by
DevEUI, measurement, and field. It removes values before aggregation to avoid mixed value
types. Every required source must have a timestamp within the existing 240-minute limit.
Missing, invalid, and future timestamps fail. A new diagnostic point or a point from another
device cannot refresh a required source. Other buckets retain their general newest-point check.

ATMOS and matric checks cover the approved `data_sum` response source for each matching SDI
device. They measure response arrival, not the validity of every decoded scalar. They do not
prove historical completeness or equal delivery across all stores. The UV device requires its
canonical irradiance measurement. Battery and radio fields cannot satisfy these checks.

Only the Influx service watchdog received the final corrected runtime image:

`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-runtime@sha256:32b5a8fb4a8f86b28f269a6c92f04f321868285bdb711a7051324400ec378a52`

A direct probe of the initial image passed at 00:45:38 UTC on October 8. All 105 source fields
were current. Its Job had no API token mount, Event write, or webhook call. Both guarded image
patches preserved each original CronJob specification apart from its image. Other runtime
consumers, resource limits, credentials, placement, and schedules remain the same.

The initial scheduled Job `influxdb-watchdog-29857027` completed at 01:07:18 UTC. All 105 field
checks passed at 01:07:14 UTC. The complete watchdog reported eight healthy checks and zero
problems.

The first Intent review found a caller timing error. The watchdog captured time before its Flux
request. A valid point arriving during that request could then appear to be in the future. The
caller regression reproduced that rejection and acceptance of a point just past the age limit.
The correction evaluates field timestamps after the response. It retains the 240-minute limit
and rejection of genuinely future timestamps. All 40 focused field, watchdog, and runtime-image
tests pass. The Standards review also required contract docstrings for five tests. Those
docstrings are now present.

The corrected image passed a private qualification at 02:01:19 UTC. That probe checked the
deployed watchdog source hash before checking all 105 fields. The natural scheduled Job
`influxdb-watchdog-29857087` completed at 02:07:17 UTC on the corrected image. It checked all
105 fields at 02:07:14 UTC and reported eight healthy checks with zero problems. Its owner UID
matches the maintained CronJob. The final private probe was removed with UID and resource
version guards.

## Scheduled Dagster East copy

The retained scheduled Job `map-dagster-artifacts-east-29855773` belongs to CronJob UID
`ebc4e8e3-f25f-46d6-9fde-dc6d237d25e4`. It started at 04:13:00 UTC on October 7 and completed
at 19:31:54 UTC. Its logs report 91,688 matching files with zero differences before publishing
the receipt `20261007T042138Z-map-dagster-artifacts-east-29855773-zc5vz`.

The receipt SHA-256 is `013dfee7a8641ae6b61f75585e491a1658d4d9da780a05e5d19573c29d52c4a8`. The
independent reader mounts only East storage, read-only, on confirmed East compute. It pins the
scheduled receipt identity and checks every receipt file. Job
`map-dagster-east-parallel-readback-20261007` completed at 01:30:18 UTC on October 8. Its Pod
ran on `pas.hart2.net.internet2.edu` in East and exited zero with no restarts. The full
byte-read check reported 91,688 matching files and zero differences. The Job took 27 minutes 40
seconds from startup through completion.

The first native-hash reader had 2,218 matching files after about 21 minutes. A pinned 50-file
timing probe verified both checksum paths. Full byte reads with 16 checkers took 2.04 seconds,
compared with 2.49 seconds for the faster native repeat. This small sample does not establish
whole-job timing or a storage cause. The actual rclone image also accepted exact fixture bytes
and rejected changed and missing files in byte-read mode.

The maintained reader now uses `--download --checkers=16`. It retains the same receipt, file
list, read-only mount, 1 CPU, 2 GiB memory, and 18-hour deadline. The
[rclone 1.75 checksum implementation](https://github.com/rclone/rclone/blob/v1.75.0/fs/operations/check.go)
uses its checker pool for byte reads. The new full reader also pins the scheduled receipt's
SHA-256 before checking files. The original incomplete reader's logs remain in the evidence
folder.

Kubernetes rotated the active reader log. Counts from a single current log therefore show a
lower bound, not a running total. The preserved completion stream includes the final checksum
summary and exact receipt confirmation. Job UID `7c1bdabd-2c59-4b27-9fce-b4d4533f4f58` and Pod
UID `3dd2692d-22c9-46d4-8e79-acef1bdae054` match the created reader. Its only claim was East
claim UID `ec1e99ff-1104-43b1-8431-3ffca4b2b2a9`.

A second East-only probe checked the published marker, receipt SHA-256, and 91,688-file count
after the full readback. It completed at 01:32:39 UTC. The initial probe had resource-ratio
admission warnings. Its replacement used equal requests and limits and had no admission
warnings. Both probes had only a read-only East mount and no API token.

The freshness patch tested the rule UID, resource version, and original expression. It changed
only the last-success expression, adding Dagster East to its three existing daily selectors.
All other rules and thresholds remain the same. At 01:34:29 UTC, Prometheus reported healthy
evaluations for freshness, terminal failure, and near deadline. The Dagster East last-success
age was about six hours, below its 30-hour limit. Its stale alert was inactive.

## Validation and remaining work

Behavior tests cover false healthy HTTP responses, missing repositories, redacted errors,
missing fields, stale fields, invalid timestamps, and the exact existing age limit. Image
context checks include the new runtime owners and shared notebook contract. The archived
operations and Influx build contexts match all packaged source files.

The first aggregate attempt stopped on an unrelated Dagster restart API fixture. Its unchanged
10-second subprocess limit expired. One focused replay passed, and a later replay timed out
earlier in the script. The workstation then reported a load average above 260. This observation
does not establish the timeout's cause. Failure traces and API calls remain in the evidence
folder. A separate maintenance task requires per-process timing and retains every restart
guard. The unchanged full gate rerun passed. This recovery does not establish the timeout's
cause.

The final corrected aggregate passed 4,614 main tests with eight skips and 148 Dagster tests.
It includes the advancing-clock regressions and the added Influx build-context case. That case
executes the real context builder without upload or cluster calls. Focused checks also passed
32 earlier application and field cases, 40 corrected field and watchdog cases, and 20 CronJob
tests, including actual Prometheus lifecycle replays.

The final aggregate includes lint and the tracked type gate with all 1,357 source files. The
new Python files have intent-to-add entries. Existing staged contents remain unchanged. Both
review axes passed the corrected snapshot. The root monitoring task is complete. The direct
runtime probes, full readback, and final receipt probe were removed with UID guards. Their
terminal results remain in the evidence folder. The retained natural copy Job remains
available.

Evidence:
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-07-monitoring-gaps-20261008T003126Z/`.
