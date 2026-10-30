<!-- working-on: Qualify direct-ODM recovery activation after the historical catalog reconciliation. -->

# IHV - TODO Tasklist

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Pending

### Priority

### Maintenance

## Deferred

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
