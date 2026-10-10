# Alert audit continued East operation: October 9

The controlled handoff qualified native audit exports and private readback in West, Central,
and East while East was the writer. West is again the writer. East is its streaming mirror. The
original receiver specification and all three backup schedules are restored.

This closes the continued-operation task. It does not qualify a whole-region outage, shutdown
of an unreachable writer, or restore of these new archives. Natural scheduled backup checks
were open at drill completion. The [later scheduled checks](alert-audit-natural-2026-10-09.md)
passed in all three destinations. The Central backup freshness alarm fired before the drill.
Its checks and thresholds remain.

## Maintained changes

The shared connection ConfigMap owns the writer host, port, TLS mode, and CA path. Both
receiver containers, the schema Job manifest, and three backup CronJobs use its keys.
Credentials and the authenticated receiver protocol retain their original settings. The drill
started no schema Job.

The backup code accepts only the declared West and East audit hosts. Its SQL check still
requires a writable database, verified TLS, and the non-superuser application role. Receipts
retain the logical source name and add the actual source host. The native build helper now
supports this backup component. The first build failed because Alpine replaced the pinned
`age=1.3.1-r6` package. Updating only that pin to `age=1.3.2-r0` produced the published image:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup@sha256:a951b984550e23192f3a87b5cf5a547afe2a525cc235a0d45e7f466e8cf682a5
```

Receiver and lag alarms select the live mirror role. Missing, invalid, or ambiguous roles
remain actionable. Target checks, the two-minute receiver delay, the 60-second lag threshold,
the five-minute lag delay, WAL reserve checks, and backup freshness checks keep their original
settings.

## Live qualification

UID, resource-version, and old-state guards protected the changes. Fresh demotion tokens,
actual PostgreSQL shutdown checks, matching system identity, and replay coverage preceded each
promotion. The database system identifier remained `7692337070881243150`. The writer moved from
timeline 3 to 4 on East, then to 5 on West.

Two ready receiver Pods used the East host. Their required region selector was `us-east`. They
ran on `k8s-3090-02.clemson.edu` and `msu-nrp.aglt2.org`. Individual node reads were forbidden
to this tenant, so node labels were not independently inspected. Both new prepared records
returned two HTTP 204 responses and exactly one matching payload per record. Verified TLS and
the application role protected readback. The drill sent no test email. The first completed East
write and readback was 198.51 seconds after verified West shutdown.

West then streamed as the East writer's mirror and replayed both exact prepared records. Loaded
Prometheus queries matched the maintained expressions through `format_query`. All five rules
reported healthy evaluation. Live role metrics showed West as mirror and East as writer. The
receiver and lag expressions were empty with a connected mirror. Actual `promtool` replays also
covered disconnection, missing metrics, invalid roles, conflicting roles, and recovery. The
existing Central backup freshness alarm was not suppressed.

Each backup used a held SQL snapshot and native `pg_dump` streamed through `age`. Publication
verified complete encrypted bytes and the receipt, private access, and anonymous rejection. All
three receipts name `ihv-alert-audit-postgres-east-rw.ihv-cenic.svc` as `sourceHost` and retain
`restoreVerified=false`. No object versions were pruned.

| Destination | Encrypted bytes | SHA-256                                                          | Completed UTC              |
| ----------- | --------------- | ---------------------------------------------------------------- | -------------------------- |
| West        | 55981           | ed1f89a61926614cf692682b2d11addddb4e6e42fa252df1c87316b0ee9a2a83 | 2026-10-09 22:43:17.772784 |
| Central     | 56088           | 0f95a41be26b0d55a801621d61067b3394dea48588a1801f612a8b0501ea9a6d | 2026-10-09 22:46:19.597068 |
| East        | 55981           | c35f333e740917e5afe3e630f7d08ee7875e3e2151f16d2095e34ff205a0a179 | 2026-10-09 22:43:17.658221 |

The first Central Pod remained in `ContainerCreating` on `hcc-nrp-shor-c6017.unl.edu` during
the bounded observation. The drill requested guarded Job deletion without forced Pod deletion.
One alternate Job added only that host to its placement exclusion and succeeded on
`ren-gp-argo-01.madren.org`. The permanent CronJob kept its original placement. This proves the
alternate export and readback path. The initial startup cause remains unknown. The drill did
not investigate the startup cause.

## Return and preservation

A fresh East token and positive East shutdown preceded West promotion. The shared connection
returned to West. The receiver's full specification matched its normal specification after the
shared connection rollout. The drill removed consumed promotion tokens. Both Cluster
specifications then matched their initial values. No fence remained active. Four synthetic
prepared records matched exactly on both copies, including the return write. All 51 original
`ihv-cenic` claims and 61 original `nrp-thingsboard` claims remained Bound with identical UIDs
and specifications.

West's checkpoint reported timeline 5. East's WAL receiver streamed timeline 5 while its
checkpoint still reported timeline 4. An initial verification incorrectly required equal
checkpoint timelines. The corrected check uses the live received timeline and exact record
replay. The drill forced no checkpoint.

The evidence retains failed observations. The first East route check occurred during promotion
shutdown and made no route change. The initial ten-second return-token window expired. The
return continued from that recorded demotion after a fresh token appeared, without another
demotion request. Newly loaded rules initially had unknown evaluation health. Their later
healthy evaluation and canonical query comparison are recorded separately.

## Validation and remaining gates

The focused suite passed 108 tests. The previous 104-test pass included the canonical
build-context suite. After the review cleanup, all 28 backup tests passed again. The native
image build and registry digest check passed. Full `make lint`, `make build`, and `make test`
passed. The main Python suite had 4743 passes and 38 skips. The isolated Dagster suite had 148
passes. Ruff, shell checks, Dockerfile lint, and all three Mypy groups passed. Strict runbook
prose scored 0.68 before this closeout update. Both source review axes cleared.

The first aggregate attempt stopped on concurrently edited Map README formatting. That file
later passed its format check, and the complete lint target passed on the rerun. The drill
stopped a separate prose check during expensive repository rename inference. The direct strict
runbook check passed. Another session advanced Git HEAD during this slice. The owned source
still matched the frozen review snapshot exactly. This slice made no Git commit.

The next natural regional backups remain an independent gate. Manual Job success does not
establish fresh scheduled success. Central's last scheduled success before the drill was 17:21
UTC, compared with West at 22:11 and East at 22:31. Broader production outage, restore, and
unreachable-writer fencing gates remain with their existing owners.

See the [maintained handoff procedure](../../../../k8s/monitoring/alert-audit-failover.md).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-alert-audit-continued-20261009T225125Z`.
