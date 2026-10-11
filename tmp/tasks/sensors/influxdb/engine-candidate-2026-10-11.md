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
Linux/amd64 race run also passes all 23 tests in **10.547 seconds**. The complete candidate
image also passes fresh native entrypoint and UI checks. Production prevention remains
unqualified until restored-copy and rollout gates pass.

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

## Complete image qualification

The maintained native build script pins the complete server inputs. It uses the upstream
Linux/amd64 static release flags and embeds UI release `OSS-v2.9.0`. The UI archive hash is
`9cb2df818f1f5badc23e051f51eef7e8b143540233947606eadad309f395bb0e`. Swagger comes from upstream
OpenAPI commit `8b5f1bbb2cd388eb454dc9da19e3d2c4061cdf5f`. Its hash is
`47f91c7d44de1ce56c02390fde14d13ca82060b3e74d018de8c1e4b86b27e264`. The official image recipe
installs the server at `/usr/local/bin/influxd` and retains CLI 2.8.0.

The base image is:

```text
index.docker.io/library/influxdb@sha256:2ebba15787d0567ff24b984e1dfdbae8e273b4522b3191ba1bf85b66a1484496
```

Job `influx-engine-image-20261011` has UID `0d9ac2a5-9091-4cbb-bf1d-1e6a70a98cf1`. Its Pod UID
is `ef4efd2e-e4cf-452f-9e36-f06b88cff995`. Both compilation and publication exit zero, and the
original Job reports `Complete`. Compilation takes 213 seconds. The Job has zero retries and a
1,500-second deadline. Compilation has a 1,080-second limit. Publication and evidence handoff
share a 330-second limit. Both commands have a 15-second kill grace.

The immutable controls pin the source, build script, patch, and publication script. The
compiler mounts no credentials. Only the publisher mounts the existing `gitlab-registry-push`
Secret. Neither container mounts a production claim or service-account token. Equal resource
requests and limits bound the disposable work directory. Native Crane publication uses the
previously qualified overlay workflow and a new candidate tag. No production image changes.

The published candidate is:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-engine@sha256:dc16222980e28679c34fcf5f40ee18939bb884e96b392b1ae65817b5cc4b1051
```

Readback preserves every base layer and the complete runtime configuration. The added layer
matches its native checksum. The static server binary hash is
`7ab7bef3c4628aa73b1e7d3069a673440d4036bd649afc3c290be822cc274c50`. Native and host publication
evidence passes hash, length, and independent readback checks.

The initial JavaScript probe selects AppleDouble metadata from the upstream UI archive. That
probe does not qualify JavaScript behavior. The maintained script now selects a real script
referenced by the UI index. This check changes no compiled engine or asset bytes.

The first fresh-image check stops at the stock CLI version assertion. The CLI reports `dev`,
although the official image installs the upstream 2.8.0 package. The stable
[CLI tag](https://github.com/influxdata/influx-cli/releases/tag/v2.8.0) resolves to its
reported commit, `8cdf40161d7662e942582086853fca948fc1a842`. The exact published 2.8.0 binary
hash is `ee515aa3d5b6c35331fd34e9df720c7f3fe568a8bc4208f18c4052c6cf1f7563`. The corrected check
requires that artifact hash and commit instead of accepting the version label.

The corrected fresh-image Job UID is `4d3e8ebc-99a8-402e-9d6c-bc8727180b53`. Its Pod UID is
`284a59d4-ec67-4204-a77f-2bed714712ec`. It exits zero at `2026-10-11T09:35:27Z`, and the Job
reports `Complete`. It verifies the exact server and CLI binaries, actual entrypoint startup,
health, readiness, UI HTML, the index-referenced JavaScript, and Swagger. The real script has
15,329 bytes and SHA-256 `cc27dc98e2541fc5c05ed1cffe740d5f5b25650de257bee3f90dee1e5e3218bd`.
This Job mounts no production claim, credential, or service-account token. It retains only the
existing registry pull-Secret reference.

Both fresh-image Jobs have zero retries and five-minute deadlines. The first failed check and
its terminal proof remain retained. The corrected check starts only after that failure becomes
terminal. No image rebuild or infrastructure investigation follows the CLI metadata mismatch.

The final native build script and repository checks retain the corrected real-script probe.
Private controls, logs, terminal identities, and publication receipts are under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-engine-image/`.
Restored-copy checks and production acceptance remain open.

## Captured-copy qualification

The candidate passes the required captured-copy checks through two native runs. The bulk run
completes both full comparisons. A focused run completes the remaining replication and rollback
checks. The bulk run remains recorded as failed. No production upgrade occurs in either run.

The fixed source is the October 10 complete Central backup. Its 92 files total 238,056,300
bytes. Both runs mount that claim read-only. The focused run verifies all source hashes before
and after its checks. Each run uses local disposable database copies, loopback servers, no
service-account token, and a policy that denies external Pod traffic.

The candidate and stock binaries retain their qualified image digests. The existing operator
token enters through the namespace Secret reference. The registry pull Secret reuses the
existing registry credential through an in-memory namespace copy. No new credential or password
manager is required. Credential bodies and database authentication records stay out of host
artifacts.

Bulk Job `influx-engine-rehearsal-v4-20261011` has UID `2aaca0c6-d407-41a4-a8c4-68a0514ce21f`.
Its Pod UID is `fe521295-51ac-49ff-ba28-af9f78a5a5b3`. Candidate startup uses default token
hashing. Persisted metadata identities and permissions remain equal. Two of six stored active
tokens authenticate on stock 2.7.12. Four already receive HTTP 401. Every response remains
unchanged after migration and hashed-token full backup restore. The API no longer exposes the
original plaintext tokens.

Both full comparisons pass all 87 captured-prefix windows across four buckets. Each comparison
preserves 56,020,590 valid native field records, including exact timestamps, field types,
values, and all tags. Each also matches 2,007,359 excluded DS18B20 sentinel records. The raw
backup preserves those excluded records. Both sets of canonical hashes match the fixed prior
reference. Duplicate identities fail qualification. A separate candidate query confirms all
four captured latest-time bounds. No second latest-time probe result is claimed.

The hashed-token restore uses CLI 2.8.0 and the existing operator token. Each full restore
reopens the server before inspecting replication queues. The bulk run then fails with HTTP 400
because its replication fixture requests a 16 MiB queue. Upstream requires at least 33,554,430
bytes. The maintained fixture now requests 32 MiB. This request failure does not invalidate the
two completed comparisons, but the original Job still reports `Failed` with exit one.

Focused Job `influx-engine-compatibility-20261011` has UID
`7f1e31a2-09f3-4405-9b56-94e7af344923`. Its Pod UID is `3001c86b-0d74-4701-9590-615ca7ae4734`.
It starts after the bulk Job becomes terminal. It repeats the same full restore, token
migration, hashed backup restore, and metadata checks. It omits only the two completed bulk
comparisons and labels that scope in its result.

Real replication passes from 2.9 to 2.7 and from 2.7 to 2.9. Each direction preserves four
native fields: integer, float, boolean, and string. Exact source and receiver row hashes agree.
Both stream response codes are 204. The pristine physical copy retains 1,871 files and
644,593,544 bytes before rollback startup. Its complete file hashes remain unchanged. Stock
2.7.12 reopens that copy and preserves the original metadata and all six token responses. Every
server stops with `SIGINT` and exit zero. The focused Job exits zero and reports `Complete`.

The earlier three attempts expose direct harness errors: missing organization scope, unopened
queues after full restore, and an incorrect assumption that every active token authenticates.
Each corrected attempt starts only after the prior attempt becomes terminal. Their failed
results remain retained. No infrastructure diagnosis follows these fixture errors.

The final harness also closes expected HTTP-error response resources. A strict native probe
checks the final function against real authorized and denied responses. Source receipts isolate
that cleanup from the bulk-run body. The focused controls retain the final maintained body,
except for the two explicit comparison omissions and scope label. The queue-size correction
changes no comparison, backup, token, or rollback body.

Private evidence is retained at:

- `/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-rehearsal-v4/`
- `/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-compatibility/`

The bulk export verifies 186 files and 1,161,603,299 bytes. The focused export verifies 11
files and 1,087,799 bytes. Every file passes host size and SHA-256 readback before handoff
release. Both complete comparison reports retain matching raw CSV receipts. The failed bulk Job
and successful focused Job keep separate identities and terminal receipts. This combined
evidence qualifies the captured copy. It does not provide a current production recovery copy.

## Remaining production gates

The complete candidate image and fresh runtime checks pass. Preserve its pinned upstream UI
assets and runtime contract. The pinned source fetches UI release `OSS-v2.9.0` with its
published checksum. A server binary without those assets does not qualify.

The captured-copy checks above pass. Retain a verified current production recovery copy before
any guarded production rollout. Update backup and restore-drill images for hashed-token
support. Require fresh workload, ingestion, public-query, replication, and natural watchdog
acceptance after the rollout.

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

The captured-copy harness adds ten focused tests for native row identity, malformed CSV, backup
input guards, token response preservation, organization scope, and credential-safe CLI errors.
All ten pass. Final `make all` passes 5,077 general tests and 148 Dagster tests. The 38 general
skips retain their documented exemptions. Formatting, lint, type, and build checks also pass.
The final aggregate completes in 262 seconds after the queue-size correction. Prose checks pass
for every changed record and guide.
