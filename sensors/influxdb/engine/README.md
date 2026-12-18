# InfluxDB engine candidate

This directory holds a small shutdown patch for InfluxDB OSS **2.9.1** and its native
regression test. The compatible v2 release retains Flux. InfluxDB 3 does not retain that query
contract.

The patch clears the last queued gauges after all level workers exit. It does this while
holding the existing engine lock, before another caller can restart workers. It changes no
planner policy, data format, alert threshold, or single-file exclusion.

The regression test creates two native TSM files and completes a real full compaction. It
verifies 400 native values, the idle state, stopped workers, and unchanged TSM bytes. It then
verifies that a single-file tombstone still produces visible planned work after re-enable. The
pristine release retains a queued value of `1` after `Shard.Free()`. The patched source exports
`0` after the same stop.

## Flux duplicate-row qualification

The deployed 2.9.1 candidate passes the saved historical bulk-replay workload. Two isolated
2.7.12 controls reproduce the exact captured duplicate identity after replay. The confirmation
control returns that point once before replay and twice after it.

The candidate passes ten replay cycles with four concurrent readers. All 20,724 exact-identity
queries return one record with the expected native type and value. Forty query intervals cross
ten native cache snapshot starts. Final full-week parity matches all 1,904,409 valid records,
9,730 excluded sentinels, and the saved source hash. Both engines stop cleanly.

This qualifies the deployed candidate against the retained defect. It does not identify the
internal engine cause or attribute prevention to the separate queue-gauge patch. Keep the
cache-drain check for operational acceptance. Preserve the original duplicate capture, native
logs, complete saved export, replay inputs, and failing controls. See the
[qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/flux-qualification-2026-10-13.md).

The October 12 attempts fail before reading the workload. The October 13 recovery uses a
placement qualified by a fresh native backup. The complete local evidence copy passes all
retained checksums. No further evidence-recovery mount is needed for this workload. Earlier
admission and mount limits remain in the
[retry record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/flux-reproduction-retry-2026-10-12.md).

## Source identity

The upstream commit is `d4fa1941fd4adb29a556e774de426dfbab72f346`, tagged `v2.9.1`. The source
archive URL is:

```text
https://codeload.github.com/influxdata/influxdb/tar.gz/d4fa1941fd4adb29a556e774de426dfbab72f346
```

The archive SHA-256 is:

```text
0d6d47516cd385285e878dac92e04b534667788449cf42e7bf6a96bb050c368f
```

The patch applies only to that source. Verify the archive and pristine engine hash before
applying it. The
[candidate record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md)
contains the remaining qualification gates and private evidence receipts.

## Native regression check

Download and verify the pinned source archive. Extract it into a disposable directory. Copy
`idle_queue_test.go` to `tsdb/engine/tsm1/ihv_idle_queue_test.go` in that source tree. Use the
upstream Flux build helper:

```sh
export GOPATH="${TMPDIR:-/tmp}/ihv-influx-gopath"
export PKG_CONFIG="$PWD/scripts/pkg-config.sh"
go test ./tsdb/engine/tsm1 \
  -run '^TestIHV_CompletedCompactionIdleShutdownClearsQueue$' \
  -count=1 -timeout=45s -v
```

The pristine command must fail on the queued value after the completed idle-shard stop. A
different failure does not qualify the reproduction. Apply `idle-queue.patch` with zero fuzz.
Then run the native regression and the related race checks:

```sh
patch --batch --fuzz=0 -p1 < /path/to/idle-queue.patch
go test -race ./tsdb/engine/tsm1 \
  -run '^(TestIHV_CompletedCompactionIdleShutdownClearsQueue|TestEngine_DisableEnableCompactions_Concurrent|TestCompact.*|TestScheduler_RunnableWhenOnlyQueueDepthsSet)$' \
  -count=1 -timeout=120s -v
```

Production deployment requires the complete candidate image and current recovery gates. The
native test does not qualify Flux duplicate-row prevention, token migrations, backup/restore,
replication, the UI, or production service behavior.

The upstream source and fixture helpers use the MIT license retained in `LICENSE`.

## Complete native build

`build_candidate.sh` builds the complete server in the pinned upstream Linux/amd64 CI image. It
checks the source archive, engine patch, UI archive, and Swagger contract before compilation.
It embeds the UI and Swagger assets with the upstream release build tags. The binary reports
`2.9.1-ihv.1` and identifies the upstream source plus the patch commit.

Run it with a new disposable work directory and the pinned patch. The native Job mounts both
controls read-only. Its command has an 18-minute limit. The script verifies static linking,
starts a disposable loopback server, and checks health, readiness, UI HTML, JavaScript, and
Swagger bytes. It stops that server before creating the publication layer.

The layer replaces only `/usr/local/bin/influxd`. Native publication appends it to the pinned
official 2.9.1 image. The stock CLI, entrypoint, configuration, and base layers remain
inherited. Require exact published-manifest and configuration readback before accepting the
image. This build preflight does not replace restored-copy or production qualification.

The qualified candidate digest is recorded in the linked candidate record. Fresh native checks
verify the actual entrypoint, server and CLI binaries, readiness, UI HTML, index-referenced
JavaScript, and Swagger. The stock CLI matches the published 2.8.0 artifact byte-for-byte but
reports `dev`. Verify its recorded release hash and commit when checking that binary.

## Restored-copy rehearsal

`rehearse.py` checks an upgrade against a fixed, previously qualified full backup. Run it in a
native Linux/amd64 Job. Mount the backup read-only and use a new disposable work directory.
Disable service-account token mounting. Deny external Pod ingress and egress. The database and
evidence servers listen only on Pod loopback. The fixture creates no Service.

`rehearse.py` owns workflow ordering, backup guards, and evidence handoff. Copy it with
`rehearsal_http.py`, `rehearsal_process.py`, `rehearsal_parity.py`, and `rehearsal_rows.py` to
`sensors/influxdb/engine/` under one payload folder, and set `PYTHONPATH` to that folder. These
owners handle metadata and token checks, native process lifetime, row and replication parity,
and native row identities.

Supply the existing operator token through a namespace Secret reference. Keep token values out
of controls, logs, and host artifacts. The registry pull reference uses the existing registry
credential. It does not create a new credential or require a password manager.

The command accepts the backup directory, its complete file hashes, and a fixed comparison
reference from the prior qualified report. It also accepts pinned server and CLI paths. The
native controls retain their exact hashes. Run the command with these explicit inputs:

```sh
python -m sensors.influxdb.engine.rehearse --work /work/rehearsal \
  --backup /snapshots/full/CAPTURE --backup-hashes /controls/backup.sha256 \
  --expected /controls/expected.json \
  --stock-influxd /work/bin/influxd-stock \
  --candidate-influxd /work/bin/influxd-candidate --influx-cli /work/bin/influx
```

The reference JSON contains `bucketBounds` and `windows`. Each window has `bucket`, `start`,
`stop`, and `expected`. The expected fields are `sortedRowSHA256`, `validRows`, and
`excludedSentinels`. Derive these fields from the prior qualified restored-copy results. Supply
`INFLUX_ORG` and `INFLUX_TOKEN` through the existing configuration and Secret convention.

The fixed comparison windows cover every captured bucket prefix. The comparison preserves
timestamps, native value types, values, and all tags. It rejects duplicate identities. Only the
existing DS18B20 `327.6` exclusion applies. Compare its excluded-row count too, and preserve
the raw backup.

The fixture restores with the stock server and restarts it before inspecting runtime queues. It
preserves an exact stopped physical copy before candidate startup. Candidate startup uses
default token hashing. Require the same token responses and persisted permissions after
migration. A denied token in the stock baseline must remain denied. Do not report every active
authorization as usable merely because its stored status is `active`.

The hashed-token backup restore uses CLI `--operator-token` with the existing operator token.
Require complete window comparisons after both candidate startup and backup restore. The
fixture then tests replication in both directions between the stock and candidate servers.
Finally, it starts the untouched physical copy with the stock server and verifies its metadata
and token responses. Stop each server with `SIGINT` and require a zero exit before reuse.

Verify every exported artifact's size and hash before releasing the evidence handoff. Require
the original Job's terminal success. These checks qualify the captured copy. Production still
needs a current recovery copy, guarded rollout, live consumers, and natural watchdog
acceptance.

Upstream documents the default hashing change and downgrade limits in its
[token guidance](https://docs.influxdata.com/influxdb/v2/admin/tokens/). A hashed database
cannot be rolled back by changing only the image to 2.7.12. Keep the verified pre-upgrade copy
intact.

## Production upgrade and recovery

The [engine patch](../k8s/engine-upgrade.patch.yaml) owns the pinned production image, existing
registry pull reference, and graceful shutdown hook. Apply it only after a verified current
recovery copy exists for the affected database. Upgrade the standby first. Keep the primary
available until the standby passes authenticated and public-query acceptance.

Resource reconciliation preserves the running engine image. It reports the actual server
version and keeps the original standby-first order. It cannot silently downgrade a hashed
database through the old resource patch.

Retain a stopped physical copy before token hashing. Compare every source and copy file by size
and SHA-256. Encrypt the complete archive and verify decryption restores the same files. Start
a disposable copy with the pinned stock 2.7.12 server. Require unchanged metadata, token
responses, and fixed-window query results. Stop that verification server with `SIGINT` and
require exit zero.

The recovery archive uses AES-256-CBC with PBKDF2 and 200,000 iterations. The immutable
`nrp-thingsboard/influx-preupgrade-recovery-20261011` Secret retains the existing
`admin-password` and `admin-token` values. Its `admin-password` key decrypts the archive. This
retained Secret allows the current authentication Secret to rotate without invalidating the
recovery copy. Keep its values out of logs and host artifacts. Export only encrypted archives
and sanitized receipts. Verify ciphertext size and SHA-256 before releasing the native evidence
handoff.

Restore the pristine physical copy with stock 2.7.12 for rollback. Preserve the upgraded files
separately and replay later writes from the healthy peer or retained ingestion archive. A plain
image downgrade cannot restore hashed token access. Keep the recovery Secret and encrypted
archives until the recovery retention decision releases them.

The
[production record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/influxdb/production-upgrade-2026-10-11.md)
retains controller guards, recovery receipts, rollout identities, and live acceptance.
