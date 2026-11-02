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

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
