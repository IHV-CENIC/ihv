# LACCD monitoring placement: October 5, 2026

Exclude `nrp-01.laccd.edu` from the alert email bridge and both ChirpStack archive deadmen.
Keep the existing West preference and all other node exclusions. The schedules can use other
eligible nodes. Node repair is not a prerequisite for these checks.

## Failure evidence

The 09:02 Pacific archive and email Pods reported sandbox creation RPC EOF errors. At 09:35,
both archive Pods reported `FailedKillPod` and `KillPodSandboxError` with RPC EOF. The email
Job `ihv-prometheus-alert-email-29853635` also failed on LACCD. Its init container ended with
exit 255 and `Unknown`. Its main container never started, and the init log was empty.

The node reports Ready. Later runs succeeded elsewhere. These results do not prove node repair
or establish the email init failure's exact cause. Retain the scoped exclusion until node-side
diagnosis and separate-day starts qualify these paths. Review it by October 12.

## Maintained and deployed scope

Add LACCD only to the `email-bridge` and `archive-deadman` registry profiles. Regenerate their
three manifests. The deadman contract tests read the managed profile instead of a fixed list.

Server dry-runs and guarded patches passed for all three CronJobs and the review ConfigMap.
Each CronJob patch checked its UID and full original specification. The ConfigMap patch checked
its UID, resource version, and original data. Fresh readback matched each candidate.

The deployed registry now has 45 nodes. The source registry has 50. Preserve the five unrelated
local records and their profile differences as an open drift task. The patch changes only the
two affected profiles and adds the LACCD record. Review script bytes remain unchanged.

Images, resources, schedules, tokens, thresholds, state ownership, and notification settings
remain unchanged. No manual notification Job ran. No failed Job or Pod was removed.

## Verification

The focused registry, deadman, email-bridge, and CronJob monitoring checks passed: 67 tests.
All three schedules created fresh Jobs from the patched templates. Each Job completed on a
different eligible node, with exit zero:

| Schedule        | Job suffix | Node                               | Completion, Pacific |
| --------------- | ---------- | ---------------------------------- | ------------------- |
| Alert email     | `29853682` | `k8s-gen4-03.calit2.optiputer.net` | 10:22:32            |
| Archive deadman | `29853683` | `pas.port.net.internet2.edu`       | 10:23:12            |
| Backup deadman  | `29853683` | `k8s-gen4-03.calit2.optiputer.net` | 10:23:11            |

Both nodes are in West. The deadmen read healthy heartbeats with no failed checks. Their ages
were 35.0 and 35.5 seconds. The email bridge reconciled 12 firing alert series. This does not
prove a new message reached its recipient.

Final inventories preserve all 106 PVC names and UIDs. Only the three intended CronJob
specifications changed. Every other Deployment, StatefulSet, and CronJob specification matches
the baseline. `direnv exec . make lint build test` passed. The Python suites passed 4,536 main
tests and 148 Dagster tests, with eight skips. The final record changes also pass formatting,
and Markdown checks. No runtime source changed, so no separate coverage run was needed.

Private definitions, patch candidates, readbacks, and run logs are stored persistently at
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-05-laccd-avoid-20261005T171750Z/`.
The
[health report](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-05-admin-assistance.txt)
retains the infrastructure findings.
