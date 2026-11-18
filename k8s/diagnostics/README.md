# Kubernetes diagnostics

Run read-only Prometheus queries with an explicit report path:

```sh
python k8s/diagnostics/prometheus_query.py \
  --query 'up{namespace="nrp-thingsboard"}' \
  --output tmp/prometheus-up.json
```

For a range query, supply both `--start` and `--end`. Each accepts a Unix timestamp or an RFC
3339 timestamp. Use `--step` for the resolution, `--url` for another Prometheus server, and
`--timeout` for the HTTP timeout in seconds.

The helper checks for an API success response before it writes the report. Help and option
validation do not contact Prometheus.

Other retained scripts preserve specialized incident procedures. Some contain fixed inputs or
change live resources. Review the script and its inputs before running it.

The `cron_alerts/` commands accept explicit job names and report paths. Run each command with
`--help` to list its required inputs. Store reports under `tmp/`.

- `probe.py` renders a Ceph and DNS probe from a CronJob JSON snapshot.
- `runtime-smoke.py` renders a runtime smoke job from that fresh probe JSON.
- `retry.py` reads the current CronJob and checks its runtime image. Use `--lease` to require
  an expired lease before a retry. The command also rejects an active CronJob.
- `verify-recovery.py` reads mirror completion, lease removal, and alert recovery state. Supply
  each exact bridge resource name with `--alert-resource`. Namespace and name must match.
- `check-cached-login.py` checks cached OIDC access and removes its private temporary
  kubeconfig.

Probe, smoke, and retry commands write JSON by default. Add `--apply` to create the rendered
job. A retry preview reads the cluster. Review its inputs and current state before applying it.
Use `k8s/jobs/check_job.sh JOB NAMESPACE --wait` for status polling and log tails.

On Linux, use `cron_alerts/read-transfer-files.sh PID [path-prefix]` to inspect open data
files. The default prefix is `/data/`. This command reads descriptor metadata, not file
contents.

The retained `namespace_cleanup/` scripts use `CleanupJournal` for resource snapshots and
ordered action reports. Resource selection checks ownership, active pods, replicas, and
volume-retention rules. The journal saves a snapshot and sets mode `0600` before it requests
deletion with the observed UID and resource version. It records success only after the request
returns. Failed requests retain the snapshot without adding a success event.

The journal uses the existing output directory and JSON format. The remaining-cleanup script
loads prior actions before it creates the journal; the initial-cleanup script starts an empty
list. Service-patch actions share the same ordered log.

Both cleanup scripts call `resource_selection.cleanup_remaining_resources` for orphaned viewer
services, the NodeODM service repair, and retired ThingsBoard resources. The initial script
first handles its fixed pod and suspended-job list. The resumed script rereads each selected
viewer service before checking its guards. The shared function retains that choice and the
original sequence of reads, guards, snapshots, changes, and log entries.
