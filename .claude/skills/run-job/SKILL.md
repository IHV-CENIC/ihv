---
name: run-job
description:
  Run a one-off Job, a reader Pod, or a WAL-G restore drill in our NRP namespaces, for IHV,
  coder, or mcp, and keep its evidence before NRP removes the Pods. Use to follow a Job or a
  CronJob run, to copy a committed workload as a probe or a check, to read a claim or S3 from
  inside the cluster, or to check a WAL-G archive.
---

# Run a job

NRP removes a finished Pod within hours. So each run starts with its follow, and its evidence
goes to `tmp/tasks/<area>/<task>/`, with times in UTC. Git tracks nothing under `tmp/`. Pick
the tool by what the run must do:

| Run                                                                          | Tool                                            |
| ---------------------------------------------------------------------------- | ----------------------------------------------- |
| Follow a Job that exists, or the next scheduled or a manual run of a CronJob | `python -m k8s.jobs.follow_job`                 |
| A one-off copy of a committed `CronJob`, `Job`, or `Deployment`              | `python -m k8s.jobs.derived_job`                |
| Read a claim or S3 from inside the cluster                                   | `python -m k8s.jobs.reader_pod`                 |
| The restore check of a WAL-G archive, with a print in place of the purge     | `python -m storage.recovery.walg.restore_drill` |

The docstring of each module gives its options and its exit status. Read it before step 2.

The tools live in the IHV checkout, and `coder` and `mcp` sit beside it. Run them from IHV for
a workload of any of the three. IHV runs in `ihv-cenic` and `nrp-thingsboard`, `mcp` in
`ihv-cenic`, and `coder` in `ihv-cenic-coder`. Give `-n` for a namespace other than
`ihv-cenic`.

## Steps

1. **Approval.** Name what the run reads and writes. A copy that only reads, or a quiet probe
   whose run is safe to repeat, is routine. Each other case in the section Approvals waits for
   our approval in this conversation. Done when the run is routine or we approved it.
2. **Render.** Run `derived_job render` or `restore_drill render` with a new `--out`, and read
   `job.json`: the source commit, each image, each command, the quiet variables, the deadlines,
   and the placement. Pin the exact source SHA with `--ref` where supported. For a reader, run
   `reader_pod start --dry-run`. Done when `job.json` is the Job that we mean to send.
3. **Start.** Run `run`, `follow_job --from-cronjob`, `follow_job --cronjob`, or
   `reader_pod start` in the background. For an existing Job use `follow_job --job NAME`
   without a create. Read `launch.json`, `created.json`, stderr and the follow summary as
   available. Exit 2 can mean invalid arguments, refusal, a name conflict or a failed Job.
   Never infer absence from the exit code. On timeout or exit 4, check the name, owner and UID
   before retrying. A matching manual Job can belong to a peer. Treat a create without an
   accepted UID as uncertain unless the API refused it. Never adopt a namesake.
4. **Follow.** `derived_job` and `restore_drill` follow into `<out>/follow`, and `follow_job`
   into its `--out`. Done when `summary.json` there names the outcome: `succeeded`, `failed`,
   `gone`, `unread`, or `running` at `--timeout`.
5. **Read.** Read the logs below `logs/<pod>/`. A log in `gaps` can miss lines, and a log in
   `mixed` can hold lines of the next run. For a failed Job, `bundle` names the S3 folder of
   the failure bundle. For a reader, run `exec` and `fetch`, then `stop`. Done when the record
   gives the result and links the evidence, and no reader Pod of ours remains.
6. **Report.** Give the result to us in Pacific time, and update the TODO item.

## Approvals

- A manual run of a backup, sync, or retention CronJob waits for our approval. We never run the
  S3-to-CephFS nightly sync `ihv-s3-to-cephfs-nightly` by hand.
- `kubectl create job --from=cronjob/<archive>-retention` also purges backups and WAL. Check an
  archive with `restore_drill`. A live drill reads the whole archive and fills the scratch
  claim, so it waits for our approval too.
- A run that writes data, deletes an object, sends a notification, pushes an image, or restarts
  a database needs approval. Check all containers. A dry run and a render are routine.

## Gotchas

- The NRP admission webhooks refuse our Pod and Job creates, also a server dry run, when too
  many Pods violate CPU, memory or GPU policy. The reply says "resources utilization is too
  low". Wait for runs to end, or read through `kubectl exec` in a workload that runs. Never
  route around the webhook with a wrapper Job.
- `derived_job` and `restore_drill` read the source with `git show REV:PATH`. Commit an edit of
  the source first, or give `--ref`. To copy a workload of `mcp` or `coder`, give `derived_job`
  the option `--repo ../mcp` or `--repo ../coder`.
- Use `--investigation-open` while diagnosis needs the Job. This blocks even
  `--delete-on-success`. Automatic deletion needs approval, a saved summary, a matching UID,
  success, no failed Pod and no failed read. Review each `unresolved` item before cleanup. Omit
  deletion for a pending archive. Check other sources for missing Pods or logs. The follower
  lists proven restart limits in `capture_limits`. Record other permanent gaps with the Pod
  UID, lost interval and reason in the task record. Older runs beyond the previous restart
  cannot be fetched from that Pod. A permanent limit alone does not keep a closed investigation
  open. Never rerun a workload to replace lost evidence. Keep failed Jobs through archive
  collection. The archive saves the bundle of a failed Job below `s3://ihv-cenic/_logs/job/`,
  and `python3 -m k8s.failure_logging.read_bundles` reads it.
- A secret comes from the Secret references of the source. `derived_job` refuses an option such
  as `--token=x` in a new command word. `reader_pod --s3` gives the read-only keys, and
  `--s3 write` the keys that write.
- An unscheduled Pod has no start time, so its deadline never ends it. Stop a reader that did
  not start.
- Work Pods prefer `us-west`. Give `reader_pod --require-west` only for bulk I/O on a West
  CephFS claim.
