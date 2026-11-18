# Scheduler reader diagnostics

This patch adds private diagnostics before the upstream scheduler masks a stream-reader error.
It reports a fixed error class, Go error type, elapsed milliseconds, header milliseconds,
accepted event count and consumed byte count. It excludes the error message, stream target and
event payload. The collector in `k8s/waggle/waggle_scheduler_diagnostics.py` retains these
fields.

The patch preserves the original error return, reader limit, HTTP configuration, event parsing,
retry policy and channel delivery. It does not select a network or reader repair.

## Source identity

`manifest.json` pins the source commit, archive, module inputs, owned source files and ARM64
base image. The running H02A image identifies this same source commit. Native binary inspection
confirms Go 1.27.3 and the expected dependency versions.

The Go controls exercise the actual `Subscribe` interface in bounded child processes. They
cover unexpected EOF, scanner-token limits, timeout, connection reset, deadline and unknown
errors. They verify accepted event delivery and exclude private target, payload and error text.
Each synthetic HTTP request receives a fresh response body. The child fixture preserves the
original retry behavior without leaving background subscribers in the parent test process.

## Prepare the source

Use a new output directory for each preparation. Keep generated files under the project `tmp/`
directory. The preparation tool rejects a wrong archive and an existing output directory. An
incomplete receipt cannot qualify source for a build.

```bash
ihv_scheduler_work="$PWD/tmp/tasks/dev/scheduler-reader-qualification"
mkdir -p "$ihv_scheduler_work"
curl --fail --location \
  --output "$ihv_scheduler_work/source.tar.gz" \
  https://codeload.github.com/waggle-sensor/edge-scheduler/tar.gz/d119a000032c0531a0e32de554941197278c5139
.venv/bin/python k8s/patches/waggle-edge-scheduler-reader/prepare_source.py \
  --archive "$ihv_scheduler_work/source.tar.gz" \
  --output "$ihv_scheduler_work/prepared"
```

The tool applies the patch with zero fuzz. It checks the reviewed source hashes and preserves
`go.mod` and `go.sum`. `qualification.json` records a complete preparation after all checks
pass.

## Qualify the build

Use Go 1.27.3 and the upstream CI command `go test ./...`. Keep the original native build
settings, including CGO. Run the reader controls with the race detector. Keep caches and test
temporary files in a writable task directory. Record the actual host and toolchain.

Native activation requires Linux ARM64 qualification on the pinned base image. The build must
retain its complete test results, race results, binary hash, build information and startup
help. Require the original build Job's terminal success. A log marker alone cannot qualify the
Job. Export and verify artifact hashes before the owned artifact-handoff window ends.

## Activate the diagnostics

Publish an immutable image that replaces only the reviewed scheduler binary. Verify its source,
platform, dependencies and base layers. Preserve the original image for rollback.

Guard activation with the current Deployment UID, resource version and complete spec. Preserve
arguments, credentials, service accounts, settings and scheduling constraints. Verify API and
actual runtime identities after activation. Confirm that diagnostics reach the maintained
collector before using them to select a repair.

An instrumented build does not qualify goals-stream recovery. Keep that gate open until actual
goal delivery passes. Preserve unknown error classes and original failure receipts.
