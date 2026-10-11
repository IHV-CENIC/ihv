# InfluxDB 2.9.1 idle-queue candidate

## Result

The latest stable compatible v2 release still has the idle-shard queue defect. A native
InfluxDB 2.9.1 engine test reproduces it in **10.017 ms** after full compaction. The shard has
one TSM file, no active compactions, and an idle state. `Shard.Free()` stops its workers, but
the full queue remains `1`.

The five-line shutdown patch clears the last planned gauges under the existing engine lock.
Workers have exited before the reset. Another caller cannot restart them before it finishes.
The patched native test reports `0` after the same stop. All 400 fixture values and the TSM
byte hash remain unchanged. A real single-file tombstone still produces visible planned work
after re-enable.

The local Darwin/arm64 race run passes **23 top-level tests** in **11.746 seconds**. It covers
native compaction, the regression, concurrent stop/restart, and the upstream scheduler fix. The
Linux/amd64 race run also passes all 23 tests in **10.547 seconds**. This is a tested source
candidate. It does not qualify production prevention yet.

## Source and compatibility

The [v2.9.1 release](https://github.com/influxdata/influxdb/releases/tag/v2.9.1) is the highest
stable v2 tag returned by the upstream tag inventory on October 11. InfluxDB 3 is a separate
query contract. The v2 source retains Flux, which the current service and recovery tools use.

The [upstream queue change](https://github.com/influxdata/influxdb/pull/27428) separates queue
depth from active-running counters. It does not reset the gauges during worker shutdown. The
versioned source still updates queued gauges only during planning.

| Artifact                | Identity                                                           |
| ----------------------- | ------------------------------------------------------------------ |
| Upstream source commit  | `d4fa1941fd4adb29a556e774de426dfbab72f346`                         |
| Source archive SHA-256  | `0d6d47516cd385285e878dac92e04b534667788449cf42e7bf6a96bb050c368f` |
| Pristine engine SHA-256 | `0cf6ec653a15c46d259ec374568fa53d8fda04cda15166cead71e8ac54c3018a` |
| Patched engine SHA-256  | `5608bb95e6892a86f8eea6ad8c97e3fe3dc9e3616e085d91a354edde80b5bd69` |
| Patch SHA-256           | `3131854387237c36fd58077906a4303268b8213aaac1d8973d8a0aa62e4dc2cc` |
| Regression test SHA-256 | `98077b5d90c2a4f6a2884c4eaa039bfa800e2da8d8f549de1157ce52e24eadd9` |

The native jobs used the original context-bearing patch, with SHA-256
`57b118a790d9b60bcc7ed3a79449f711a9ed9b9a33e74fe2c77bc89dca96027b`. The retained patch omits
context lines so Git can check its whitespace. A zero-fuzz application to the pinned pristine
source produces the exact tested engine bytes. The engine and regression test hashes remain
unchanged.

The owner directory retains the upstream MIT license. The patch changes no persisted format,
planner policy, source rows, alert thresholds, or rule that includes single-file shards.

## Native Linux check

The first isolated job uses a pinned official Go 1.25.10 image. Its source and fixture hashes
pass. The Flux helper then fails because the image has no Cargo executable. No regression
verdict qualifies from that build failure.

The original Job UID is `ec1130aa-6b3c-4aa9-8f94-0e542944a9a9`. Its Pod UID is
`e8fa53eb-72ec-41a6-8353-dd1b92115ae0`. The container exits `1` at `2026-10-11T08:31:37Z`; the
Job reports `BackoffLimitExceeded`.

One corrected job changes the build environment to the pinned upstream CI image:

```text
quay.io/influxdb/cross-builder@sha256:258dfd9e6cac8a682b7ac7a6ae5979b905a1c880fcaae27d3afcdaee028b997d
```

This is the image selected by the versioned upstream CI configuration, tagged
`go1.25.10-latest`. The corrected Job UID is `254064ac-717e-42a7-8b42-cf1f6f02a6f5`. Its Pod
UID is `e41878ba-2019-481c-b54b-917d22188b50`. The container exits `0` at
`2026-10-11T08:38:02Z`. The Job reports `Complete`. The pristine source retains queue `1`. The
patched source reports `0` and passes all 23 native race tests.

The CI image initially sets both `GOPATH` and `GOROOT` to `/go`. Go prints a warning. The tests
pass, but that environment does not qualify the complete release build. A separate native probe
sets `GOPATH=/work/gopath` and verifies clean Go environment output. Its Job UID is
`fe42c576-f8d3-4a13-93b7-61048f5c3dcb`. Its Pod UID is `5a4ba395-1b23-4b40-bd47-9eb71315fdd8`.
It exits `0` at `2026-10-11T08:43:05Z`. The full image build must use the corrected path. This
probe does not rerun the engine tests.

Both jobs have zero retries and 900-second deadlines. Their command has an 840-second limit and
a 15-second kill grace. They mount only immutable controls and a disposable empty directory.
They mount no production claim, secret, or service-account token.

The first admission guard rejected Kubernetes' added ConfigMap `defaultMode` field. The shell
continued to create the authorized isolated job. Fresh identity and volume checks then verified
its complete scope. The corrected invocation uses sequential checked calls.

## Remaining production gates

Build the complete candidate image through the native Kubernetes image workflow. Preserve the
upstream UI assets and runtime contract. The pinned source fetches UI release `OSS-v2.9.0` with
its published checksum. A server binary without those assets does not qualify.

Qualify the complete image on an isolated restored copy. Verify token migration, existing
namespace-secret access, full retained-data parity, backup/restore, and replication behavior.
Retain an exact recovery path before any guarded production rollout. Require fresh workload,
ingestion, public-query, replication, and natural watchdog acceptance after the rollout.

The separate Flux duplicate-row reproduction remains unqualified. Do not claim that this
queue-metric patch prevents query duplicates. Preserve its cache-settlement mitigation and
exact row reproduction until an engine candidate passes that check.

Production controllers, images, claims, credentials, source data, and alert thresholds remain
unchanged. The original idle-shard task stays open. No new open task is added.

## Evidence and validation

Private controls and logs are retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-engine/`. A verified
private publication retains the frozen source identities, native red/pass logs, source patch,
fixture, exact Job and Pod identities, and terminal results. The closeout receipt reports the
owned repository checks and independent reviews.

The first local preflight used system `pkg-config` and failed to find Flux. The upstream build
helper corrected that dependency. Initial fixture checks also needed the upstream compaction
limiter and ordinary tombstone planning. A forced full plan rejects a single generation. The
final regression uses the real shard-free path and natural single-file tombstone plan. Those
fixture corrections do not change the recorded source patch.
