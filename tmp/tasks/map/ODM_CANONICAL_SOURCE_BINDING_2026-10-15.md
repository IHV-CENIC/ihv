# Canonical source binding for cached ODM reports

Cached routing reports can generate a source ID that differs from the existing catalog ID at
the same physical URI. The original registration path writes that second source before it
resolves product lineage. The regression reproduces the duplicate against the frozen original
owner. An initial test setup used the wrong related-product identifier. The corrected fixture
reproduces the actual source failure.

The registration owner now looks up each physical source by asset class and normalized S3 URI
before catalog writes. It rejects ambiguous matches before registering any source. A unique
match supplies the existing ID through the current `source_inputs` contract. Existing source
records are skipped, including same-ID records, so annotations and related records remain. The
product retains its planned routing identity and output URI. Its lineage uses the real physical
source. The input report remains unchanged.

The public signatures remain unchanged. The private lookup belongs beside the existing
physical-source and lineage rules. Removing it would move catalog identity policy into every
cached-report caller. The existing registration seam serves both the batch and standalone
paths. No new public option, configuration field, or catalog migration is needed.

The focused tests cover RGB and spectral sources, same and different IDs, unavailable and
available COGs, source annotations, related records, STAC bytes, report immutability,
asset-class separation, and rejection before an earlier new-source write. New uncataloged
sources retain the existing registration path. Grouped sources retain their existing
physical-input resolver.

Evidence root: `/tmp/ihv-odm-canonical-inputs-1792054588339061000/`. The aggregate gate, native
image, packaged retained-input proof, and both independent reviews pass. No production catalog
write or shared-service restart is part of this fix.

## Validation and native operator image

All 42 warning-strict focused tests pass, including 12 new cached-source cases. The full gate
passes 5,316 main tests and 148 Dagster tests, with eight expected main skips. Formatting,
lint, types, shell checks, JavaScript checks, and the frontend build pass. The first aggregate
attempt hit sandbox restrictions on Nginx's log path and sysctl read. The unchanged gate passes
with the required host access. Both logs remain in the evidence directory.

The canonical build and packaged import verifier pass. The immutable operator image is:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:c97901dd37fc88cd5b0d15f30bf28a07c5c55b868c2b7e3091afb43f19104b61
```

Build Job: `build-ihv-map-dagster-20261015-canonical-source-020243`. Import verifier:
`verify-map-dagster-24572`. The packaged probe is `odm-canonical-source-native-probe-20261015`,
UID `e987791e-e7aa-4a66-aea1-a038e289b3d9`. It completed at `2026-10-15T09:18:11Z`. The
container verifies the registration source hash against the frozen build context.

The probe exercises the real retained June 22 cached spectral report. It reuses the canonical
physical source, preserves all existing records and related records, and emits real lineage. It
also exercises the current July 3 RGB report. That folder's existing source is multispectral.
The RGB case preserves that record and uses the existing new-RGB registration path. It does not
relabel a different asset class as RGB. Both cases preserve input reports and output URIs.

The probe uses an ephemeral local catalog and synthetic COG and geometry adapters. It makes
zero real catalog or source writes. This is packaged contract evidence, not raster quality or
publication evidence. A small launcher check initially expected three build exports. The
canonical verifier also returns a fourth export. The corrected launcher retains all four and
verifies the required keys before creating the probe. No Job was created by the failed check.

The later approved [shared rollout](ODM_IDENTITY_ROLLOUT_2026-10-15.md) deploys image `c97901dd`
and passes live qualification. Retained RGB Jobs keep their original images and identities.
Both independent code reviews pass with no implementation blockers. The
stale opening status sentence was corrected. Reviewed patch SHA-256:
`eea1663a648d4f23b9ff6628ad220484d0e39653c90d62e7c57689b190e92239`.
