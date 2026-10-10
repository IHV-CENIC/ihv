# Node-review input synchronization: October 10

The live review ConfigMap now matches the maintained registry and review script exactly. This
closes the review-input drift task. The update adds the missing regional recovery and SAM
profiles to the review input. It does not deploy workload placement or repair nodes.

The old input had 46 node records. The maintained input has 52. Five profiles were absent:
`dagster-artifacts-east`, `influx-restore-west`, `map-west-outage-recovery`, `sam3-dirt`, and
`sam3-gpu`. Six node records were absent. Existing maintained incident reviews were also newer
than the live input. The old temporary evidence path was missing. This record replaces that
stale reference with retained current evidence.

## Guarded update

The patch tested the ConfigMap UID, resource version, and complete prior data. It replaced only
`cluster-node-exclusions.json`. The existing script and unrelated data remained. The ConfigMap
UID is `8c68fd3d-0d62-4373-b17e-e3030f0a1b68`. The weekly CronJob UID and full specification
remain unchanged. The source registry and script remain unchanged. This slice changed no
workload controller, node exclusion, claim, alert rule, or credential.

Both review axes accepted the operation. The first Standards review questioned the stale Fresno
review dates. The exact repository rule permits retaining an exclusion after a bounded failed
workload probe. It requires successful qualification before removal. The October 4
restore-template attachment failure and qualified rerun elsewhere support the maintained
October 4 review and October 11 deadline. The corrected packet includes that evidence.
Standards withdrew the blocker. This update copies approved dates. It assigns no new date.

## Runtime qualification

One temporary Job ran the unchanged live review template for October 10. Its complete report
matched the maintained local report. A second temporary Job added mounted-file hashes before
running that same review command. Both mounted hashes and the complete report matched. The Jobs
had no API token, retries, writable storage, or email configuration. Each execution had the
120-second deadline from the template.

The Job UIDs are `7211ed26-a153-4d4c-882c-618b58251d4d` and
`e0a848a2-c28a-449b-95f0-f484cad0e754`. Both returned exit 1 for the expected deadline report.
This is a verified policy result, not a healthy-node result. Three existing SAM3 records remain
overdue since October 7:

- `hcc-nrp-shor-c5809.unl.edu`.
- `hcc-nrp-shor-c6017.unl.edu`.
- `node-1-1.sdsc.optiputer.net`.

Their exclusion memberships, reasons, and dates remain unchanged. A separate task retains
bounded original-workload qualification. A Ready condition cannot qualify those paths. This
slice started no broad node investigation.

Cleanup saved the logs, reports, and identities, then removed both terminal Jobs with normal
UID and resource-version guards. Both Jobs and their Pods are absent. The live ConfigMap
remains synchronized. The natural Monday schedule remains unchanged.

## Validation

The maintained registry check passed. All 14 focused registry cases passed with warnings as
errors. Both server dry-runs passed. The runtime report and mounted-byte checks passed. The
shared `direnv exec . make lint build test` aggregate passed 4800 main tests and 148 Dagster
tests, with 38 documented skips. Lint, types, builds, JavaScript, and shell checks passed.
Final `make lint`, prose, formatting, and 150 owned-file links passed.

See the [registry guide](../../../../k8s/config/README.md) and
[October 4 placement evidence](../../../../k8s/monitoring/incidents/2026-10-04-influx-field-recovery.md#restore-placement-recovery).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-node-review-config-closeout`.
