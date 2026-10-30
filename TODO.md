<!-- working-on: Qualify direct-ODM recovery activation after the historical catalog reconciliation. -->

# IHV - TODO Tasklist

Keep each entry focused on its action, next step, blocker, and required constraints. Put
detailed history and results for in-progress tasks in tmp/ and link it here instead of adding a
narrative here. Record completed work in [CHANGELOG.md](CHANGELOG.md) and clean-up the tmp/
directory (move files to a permanent location or delete them). Follow the
[task document lifecycle](dev/TEMPORARY_FILES.md#task-documents).

Close timeout diagnostics when an unchanged bounded check does not reproduce the failure. An
unknown historical cause alone does not keep a task open. Reopen on a concrete repeatable
failure. Preserve failed receipts, original deadlines, assertions, and live qualification
gates.

Maintenance: Keep maintenance task text free of historical narrative. Use only the dedicated
Last completed entries for completion timestamps. Add follow-ups as separate tasks under
Current Tasks.

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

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
