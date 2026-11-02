<!-- working-on: Restore full repository gate throughput within its existing limits. -->

<!-- working-on: Qualify direct-ODM recovery activation after the historical catalog reconciliation. -->

# IHV - TODO Tasklist

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Pending

### Priority

- [/] Restore full repository gate throughput within its existing limits. The current run
  reaches its thirty-minute deadline after 75% of the main suite, with no assertion failure.
  Measure serial execution and bounded parallel execution before changing the plan. Preserve
  full collection, warning failures, the twenty-second import bound and the thirty-minute
  aggregate limit. Verify the required gate before runtime source completion or activation. See
  the [diagnosis](tmp/tasks/dev/repository-gate-throughput-2026-11-01/).

- [x] Repair public STAC navigation through the HTTPS proxy. Root, collection, item and
      pagination links retain the public `/stac` path. Native controls, both reviews, the
      required repository gate and public checks pass. Preserve catalog records and database
      access rules. See the [repair record](tmp/tasks/map/stac-proxy-links-2026-10-31/).

- [x] Close the Splat upload-test timeout diagnosis as unreproduced. The unchanged case passes
      in 1.08 seconds with the original 15-second limit. Its historical cause is unknown. The
      separate required full repository gate now passes. See the
      [diagnosis](tmp/tasks/dev/splat-upload-timeout-2026-10-31/verification.json).

- [x] Close the local bisync-test timeout diagnosis as unreproduced. The unchanged case passes
      in 1.46 seconds with the original 30-second limit. Its historical cause is unknown. The
      separate required full repository gate now passes. See the
      [diagnosis](tmp/tasks/dev/bisync-timeout-2026-10-31/verification.json).

- [x] Close the local restart-test timeout diagnosis as unreproduced. The unchanged case passes
      in 0.55 seconds with the original 10-second limit. Its historical cause is unknown. The
      separate required full repository gate now passes. See the
      [diagnosis](tmp/tasks/dev/restart-manifest-timeout-2026-10-31/verification.json).

- [x] Close the PostgreSQL initialization timeout diagnosis as unreproduced. The unchanged case
      passes in 4.18 seconds with the original 30-second limit. Its historical cause is
      unknown. The separate required full repository gate now passes. See the
      [diagnosis](tmp/tasks/dev/postgres-initdb-timeout-2026-10-31/verification.json).

- [x] Isolate the invalid Git fixture from the parent checkout under project-local `tmp/`.
      Preserve its failure assertion. All three source cases pass. See the
      [repair evidence](tmp/tasks/security/access-hardening-2026-10-30/evidence/git-discovery-fixture-repair.log).

- [x] Exclude Finder metadata from canonical runtime image contexts. Preserve real sources and
      existing build controls. All 63 affected checks, the existing archive check and the
      required repository gate pass. See the
      [repair evidence](tmp/tasks/dev/image-context-metadata-2026-10-30/verification.json).

- [x] Include nested stylesheets in the frontend import inventory test. Preserve its
      completeness check when dependencies use a vendor subdirectory. All seven cases pass. See
      the
      [repair evidence](tmp/tasks/security/access-hardening-2026-10-30/evidence/stylesheet-inventory-repair.log).

- [x] Fix the East Dagster backup test for project-local temporary paths. Preserve both
      source-race checks. Two focused cases pass. See the
      [repair evidence](tmp/tasks/security/access-hardening-2026-10-30/evidence/east-copy-test-repair.log).

- [x] Create architecture guides for sensors, ingestion, and vision/annotation. Clarify the
      Ingestion–Map boundary. Extract architecture from existing guides and link back. Keep
      commands in READMEs and runbooks. Add separate storage, MCP, and Splat follow-up tasks.

- [x] Harden public access and credential setup while preserving namespace member access. Keep
      current application login rules. Deploy sanitized-only public sensor exports and public
      file mounts. Guard private control ports. Separate Dagster runtime credentials,
      initialize Coder privately, promote the CVAT owner, and invalidate the exposed keys.
      Canonical checks cover 6,033 passes and 10 skips; all 151 isolated Dagster cases pass.
      Native checks pass. See
      [the audit and limits](tmp/tasks/security/access-hardening-2026-10-30/REPORT.md).

- [x] Create `storage/ARCHITECTURE.md` from storage design in existing guides. Describe
      authoritative copies, local/S3/CephFS flows, regional replicas, writer ownership, and
      recovery dependencies. Keep commands in runbooks and link the root overview to the guide.

- [x] Create `mcp/ARCHITECTURE.md` from retrieval design in the MCP guide. Describe source
      selection, extraction, chunking, embeddings, Qdrant, ranking, and authenticated
      search/fetch. Separate indexing from request-time retrieval. Keep commands in the README.

- [x] Create `splat/ARCHITECTURE.md` from reconstruction design in the Splat guide. Describe
      scene identity, COLMAP, CPU/GPU stages, Nerfstudio, checkpoints, and durable outputs.
      Keep setup and examples in the README. Link the root overview to the guide.

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
