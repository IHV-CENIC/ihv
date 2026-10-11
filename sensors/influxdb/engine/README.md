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
[candidate record](../../../tmp/tasks/sensors/influxdb/engine-candidate-2026-10-11.md) contains
the remaining qualification gates and private evidence receipts.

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

Production remains on its existing image until the complete candidate image and recovery gates
pass. The native test does not qualify Flux duplicate-row prevention, token migrations,
backup/restore, replication, the UI, or production service behavior.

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
