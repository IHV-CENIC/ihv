# ThingsBoard Upgrade Runbook

This runbook plans the active `nrp-thingsboard` deployment's move from ThingsBoard CE 4.2.1 to
4.3.1.3. Planning and a cloned-database rehearsal are complete; production has **not** been
upgraded. Do not turn these steps into an unattended rollout.

The target and transition follow the official
[ThingsBoard Docker 4.3.x instructions](https://thingsboard.io/docs/installation/upgrade-instructions/docker/v4-3-x/).
Those instructions permit a direct 4.2.1.x to 4.3.1.3 upgrade and require one run with
`UPGRADE_TB=true`. They also warn that 4.3.1 moves from Angular 18 to Angular 20, so custom
widgets and CSS need staging validation.

## Verified Live Topology

Evidence captured on 2026-08-05 shows that the active path is not the scaled-to-zero native
Kubernetes stack:

| Layer            | Active object                                           | Current state                                                                                                          |
| ---------------- | ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Kubernetes owner | `deployment/thingsboard-dind-auto` in `nrp-thingsboard` | One ready Pod with three containers                                                                                    |
| Application      | Nested Compose service `thingsboard-ce`                 | `thingsboard/tb-node:4.2.1`, official digest `sha256:eb8e5b98c7ed84573ea1011ff34d62d71111f930c584ee6674dab39a2316c6ef` |
| Database         | Nested Compose service `postgres`                       | PostgreSQL 16, database `thingsboard`, about 13.3 GB                                                                   |
| Queue            | Nested Compose service `kafka`                          | `bitnamilegacy/kafka:4.0`, persistent data                                                                             |
| Public endpoint  | `thingsboard.nrp-nautilus.io:8080`                      | HTTP 200 and authenticated tenant access                                                                               |
| Tenant baseline  | Live API and database                                   | 14 tenant dashboards, 35 devices, 7 rule chains, and 2 tenant widget types                                             |

The dormant `tb-core1`, transport, Kafka, Redis, ZooKeeper, and legacy PostgreSQL Kubernetes
objects are scaled to zero. Changing their 4.2.0 image tags would not upgrade production.

## Backup Contract

The `backup-manager` sidecar's daily `rsync` copies PostgreSQL's files while PostgreSQL is
running. That copy is not transaction-consistent and is **not** an upgrade or rollback backup.
Keep it only as historical best-effort media until it can be replaced during an approved
restart.

Create the actual pre-upgrade bundle from the repository root:

```bash
make thingsboard-upgrade-backup
```

The command validates parsed operator settings through the direct
`thingsboard_upgrade_backup_policy.py` owner before cluster access. That policy confines bundle
paths to the backup PVC, requires pinned numeric target releases, permits existing-bundle reuse
only for a clone drill below the configured root, selects exactly one fully ready Pod from the
read-only Pod response, and derives the reconstruction-resource snapshot from the Deployment.
The direct `thingsboard_upgrade_backup_kubernetes.py` owner executes checked namespace-scoped
kubectl reads, streams the checked-in helpers into the selected manager container, and writes
the reconstruction snapshot with a private umask. The command retains only backup sequencing,
arguments, diagnostics, and output; it does not re-export policy or transport APIs.

The command keeps production online while it:

1. selects the sole fully ready live Pod;
2. creates a custom-format `pg_dump` and compressed role dump;
3. snapshots the active Compose files and reconstruction-critical Kubernetes objects;
4. checks the archive table of contents and SHA-256 hashes;
5. restores every table into a disposable PostgreSQL 16 container; and
6. runs the 4.3.1.3 `UPGRADE_TB=true` migration against only that restored clone.

Bundles are mode `0600` below `/backup/docker/thingsboard-upgrade/<UTC timestamp>` on the
separate 300 GiB `thingsboard-dind-docker-backup` PVC. They contain credentials in the Compose
and Kubernetes snapshots; never copy them into Git, logs, or chat. The command removes its
disposable clone and internal Docker network at exit, including on failure.

The verified 2026-08-05 bundle is documented in
`reconciliation/thingsboard-upgrade-readiness.json`. Before a later production cutover, create
a fresh bundle and require these files to agree:

```text
backup-status.txt
upgrade-drill-status.txt
entity-counts.tsv
restored-entity-counts.tsv
migrated-entity-counts.tsv
widget-catalog-change.tsv
SHA256SUMS
```

The target migration intentionally replaces its system widget catalog. Total widget-type counts
may change; tenant entity counts and tenant-owned widget counts may not.

## No-Go Gates

Do not start the production maintenance until all of the following are true:

- a fresh backup and cloned migration drill exit successfully;
- the backup PVC has at least twice the live database allocation free;
- the current 4.2.1 image remains locally available by its recorded digest;
- an operator has validated all 14 tenant dashboards on a 4.3.1.3 staging clone, including both
  tenant widget types, browser console output, date/time controls, aliases, and current
  telemetry rendering;
- a maintenance window and rollback owner are named;
- ChirpStack/HTTP writers are expected to tolerate the short service outage, or are paused;
- no unrelated nested Docker or Kubernetes rollout is active; and
- the rollback bundle path and `SHA256SUMS` have been copied into the operator record.

The database-only rehearsal does not satisfy the Angular 20 browser gate.

## Production Cutover

Use the exact Compose file mounted at `/workspace/docker-compose.yml`; do not touch the dormant
native Kubernetes stack. Run all nested Docker commands through the ready manager container.

1. Capture the live API inventory and current telemetry timestamps. Run a fresh verified
   backup. Confirm production still serves HTTP 200.
2. Back up the current ConfigMap independently, then change exactly one Compose image value
   from `thingsboard/tb-node:4.2.1` to `thingsboard/tb-node:4.3.1.3`. Confirm the mounted file
   changed and every other Compose value is byte-equivalent.
3. Pull 4.3.1.3 before the outage. Record its repository digest. Do not prune 4.2.1.
4. Stop only `thingsboard-ce`. Keep PostgreSQL and Kafka running.
5. Run the one-time migration once:

   ```bash
   docker compose run --rm -e UPGRADE_TB=true thingsboard-ce
   ```

6. Require the foreground migration to end with `Upgrade finished successfully!`, then start
   `thingsboard-ce` and wait for authenticated health. Never rerun the migration after it has
   succeeded.
7. Verify login, all 14 dashboards, both tenant widget types, current telemetry, WebSocket
   updates, MQTT/HTTP ingestion, rule-chain processing, and empty error logs. Compare the
   tenant entity counts with the pre-upgrade bundle.

Keep the validation window short. If the application does not become healthy or a tenant
dashboard/widget fails, stop it and begin rollback instead of making ad hoc database changes.

## Rollback

Changing only the image tag is safe **before** the database migration runs. After a successful
migration starts, 4.2.1 must not be pointed at the 4.3.1.3 schema.

1. Stop `thingsboard-ce` and stop external writers. Do not delete the failed target container
   or logs until they are captured.
2. Restore the backed-up ConfigMap/Compose file so it references 4.2.1, and verify the recorded
   4.2.1 digest is still local.
3. Terminate remaining sessions to `thingsboard`, drop and recreate that database, then stream
   `thingsboard.dump` through PostgreSQL 16 `pg_restore` with `--exit-on-error`, `--no-owner`,
   and `--no-privileges`. PostgreSQL roles already exist; retain the compressed globals dump
   for full-cluster reconstruction.
4. Start only the 4.2.1 Compose service. Verify authenticated health and compare tenant entity
   counts with `entity-counts.tsv` before reopening writers.
5. Reconcile telemetry timestamps around the maintenance window. If 4.3.1.3 processed queued
   messages before rollback, audit Kafka offsets and ThingsBoard timestamps before declaring
   recovery complete; do not assume a database restore also rewinds Kafka.

If exact database-and-Kafka point-in-time rollback is required, stop both services and take a
quiesced, versioned Kafka copy plus the logical database dump immediately before cutover. The
online bundle protects all committed database data at its snapshot time but does not capture
later Kafka offset changes.
