# Retry after an ODM metadata failure

The native October 14 trials lost their original metadata Pods before any processor existed.
The old retry owner rejected these entries because they had no processor identity. Recovery
used public lower-level builders in a separate controller. This slice adds that case to the
existing explicit retry owner and CLI.

The new path requires a failed entry with a metadata-failed or metadata-missing reason. Its
recorded metadata Job must match the candidate and current orientation version. A low-resource
preflight preserves the approval bytes and uses a distinct token-specific Job. A running or
successful original metadata Job rejects this recovery. Processor admission requires the
successful preflight for the requested token. Source eligibility and publication holds remain.

The processor retry records the original failed stage, Job identity, namespace, version, and
reason in retry history. It records the successful metadata Job and its token as active
execution evidence. A later processor retry validates that identity and keeps the same verified
cache path. The local processor downloads sources again and checks full source bytes, cache,
family, orientation, and RTK evidence. CephFS retries retain their existing workspace policy.
Neither action deletes an original Job or invents an earlier processor.

The public interface keeps the existing two commands and required retry token. Policy stays in
`ingestion/direct_odm_batch_retries.py`. The shared Kubernetes adapter and public Job builders
retain transport and rendering ownership. No new CLI option or caller wrapper is needed.

An immutable slice baseline is in `/tmp/ihv-odm-metadata-retry-20261014/`. It snapshots the
previously staged RGB slice separately. That slice was committed as `d87ae460` during this
work. This slice does not stage or commit files and preserves that commit.

The new public-path regression first fails on the original missing-processor rejection. Focused
checks cover both workspace policies, unchanged source fields, preflight-only approval
preservation, matching tokens, current versions, terminal metadata, existing processor refusal,
subsequent cache reuse, and the real CLI dispatch. The existing native trials keep their pinned
image and separate controller.

## Validation and operator runtime

The focused warning-strict checks pass 99 tests. The full repository gate passes 5,273 main
Python tests and 148 isolated Dagster tests. Eight main tests have expected skips. JavaScript,
shell, frontend, formatting, lint, and types pass. The first aggregate attempt stopped because
the sandbox denied Nginx log access and a macOS network read. The same aggregate command then
passed with the required local access. No check or warning threshold changed.

The native image build and packaged import verifier pass. The operator image is:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:e20521ad6c7f3b9dea77f2cc7e13213a19070e7149467175773d8b0116bb2e93
```

Build Job: `build-ihv-map-dagster-20261014-odm-metadata-retry-172739`. Import verifier:
`verify-map-dagster-w5p45`. Native retry probe: `odm-metadata-retry-native-probe-20261015`.

The native probe verifies both changed source hashes and reads the exact retained RGB and
multispectral failures. It audits their successful token-specific preflights, rejects the
existing processors, and rejects a different preflight token. It preserves both cloned approval
files byte for byte. Its adapter refuses Job creation and deletion. The probe reports zero Job
mutations.

Caller search finds only the operator CLI. The checkout entrypoint and packaged helpers are
runnable. The new cache-token field stays in approval execution state and retry history.
Existing batch transitions can observe the submitted processor normally. No catalog schema or
long-lived server consumer changes in this slice.

Independent Standards and Intent reviews pass. Standards found missing contract docstrings in
the eight new tests. The correction adds them and leaves the normalized executable AST
unchanged. The affected Standards review then passes. All 99 focused tests and Ruff pass again.
No production source changed after the full gate or packaged native probe.

Review evidence stays in the immutable slice directory. The initial review patch has SHA-256
`97d75926c5976249f4d41b526c50103fed3c16438d1e997dbb44aca550425340`. The docstring correction
has SHA-256 `a4cf2342a4ed156a360e50e466cd41c44d5bc24894880c30b8bad3bcfdc85e75`. The parent
raster qualification remains open.

## Actual native metadata recovery

The June 22 Big 2 follow-up now exercises the changed public helper with a real retained
metadata failure. A fresh token-specific local preflight succeeds. Its five reports verify 376
source files, 94 complete families, nadir orientation, and fixed RTK. The helper creates a real
processor and records the original metadata stage, reason, Job, version, and matching cache
token in retry history. The controller preserves original source approval fields.

Independent readback verifies all 16 journal objects. The second processor download completes,
and its native process container starts with the matching cache. This is actual retry and
admission evidence. Final processing and raster qualification remain open. See the
[spectral recovery record](ODM_SPECTRAL_FOLLOWUP_2026-10-15.md).
