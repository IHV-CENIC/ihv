# October 10 actionable backlog closeout

The tracker falls from 26 to 20 open top-level rows. Three inactive follow-ups are retired.
Three more rows are removed by merging duplicate requirements. No new open row is added. This
is a scope closeout, not six completed migrations. The
[original requirements and counts](evidence/backlog-closeout-2026-10-10.json) remain retained.

## Retired work

Retire the future parser review. Reopen before a client or parser upgrade, or after a new TLS
failure. Keep certificate and hostname checks. Preserve the serial-zero CA constraint and the
[qualified transport](../../k8s/sdk-tls-qualification-2026-10-10.md). No future parser passes
from this decision.

Retire the aged archive pruning review. Reopen for an observed eligible deletion or a retention
failure. Keep 720 complete private archive and receipt pairs per region. Protect exact object
versions. No natural aged deletion is claimed.

Retire optional CVAT ClickHouse recovery. Reopen for analytics activation, a real backend
dependency, or a request to recover historical data. Keep the original claim and Helm
dependency. Do not start a competing writer.

## Merged requirements

One legacy cleanup task replaces three rows. It retains every named resource, fence, claim,
process-stop gate, and history requirement. Act on host return or required reuse. Do not poll
unavailable hosts.

Regional recovery targets and resync limits become common conditions for the existing recovery
tasks. Targets and failover remain unqualified. The broad preparation task now states the
remaining Map and ThingsBoard native PostgreSQL gates. TimescaleDB remains separate. Completed
fixture results stay recorded.

## Checks and limits

A fresh CVAT read confirms `ANALYTICS_ENABLED=False` and only the `default` database alias.
This supports the inactive dependency decision. It does not prove complete annotation-service
health. The first selector matched no Pod. The corrected check uses the deployment's actual
selector and records the Pod UID. No deployment, database, or settings change.

All 41 archive backup and manifest tests pass. They check complete-pair retention, exact
versions, privacy gates, and protection after publication failure. They do not prove a natural
aged pair was removed. Scheduled archive restore and key proof retain their separate records.

Central CVAT copy, recurring capture, Qdrant handoff, complete report readback, and complete
shared-database recovery remain open. Central Influx restore and unique legacy-history recovery
remain open. Data-integrity defects and application compatibility work remain open. SouthEast
paths stay unqualified. Healthy-region recovery does not require that site's repair or
administrator access.

This slice changes four record files only. Live resources, claims, fences, routing, deadlines,
schedules, and credentials stay unchanged. Unrelated notebook work and earlier completed-task
removals are excluded from the commit. Checks cover the fresh read, 41 tests, Markdown, prose,
counts, retained requirements, local links, and independent scope review.
