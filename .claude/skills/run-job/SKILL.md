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

Set `NRP_CONTEXT` to the approved context. Read Cluster access in `k8s/README.md`. Use the
tenant account. A permission check never grants task approval. Stop on a denial. Do not retry
through a different account or workload.

## Check a submission

Apply the same technical checks to routine and newly approved runs. Check the exact context,
namespace, commands, mounts, credentials and resource requests of each container. Include init
containers. Review reserved capacity, placement and deadlines. Match the effects to our
approval. Reassess any change outside its scope. For a saved render, run
`python3 -m common.io.nrp_preflight < job.json`. Resolve blockers and review advisories. The
follower, derived Job and reader run a server dry run before creation. A warning or failure
stops creation. Correct the cause and repeat validation on the corrected object. Following an
existing Job needs no create.

For `--from-cronjob`, render the Job with
`kubectl --context "$NRP_CONTEXT" -n "$NS" create job "$JOB" --from="cronjob/$SOURCE" --dry-run=client -o json`.
Keep the render private. Review it and run `python3 -m common.io.nrp_preflight` with the
reviewed JSON on stdin. Set `NRP_REVIEWED_JOB_SHA256` to the printed digest for that launch.
The follower stops if the live template produces a different Job. Review the new render before
trying again. A digest confirms the reviewed content and grants no permissions.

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
   without a create. Read `launch.json`, `created.json`, stderr and the summary as available.
   Exit 2 can mean invalid arguments, refusal, a name conflict or a failed Job. Never infer
   absence from the exit code. On timeout or exit 4, check the name, owner and UID before
   retrying. A matching manual Job can belong to a peer. Treat a create without an accepted UID
   as uncertain unless the API refused it. Never adopt a namesake.
4. **Track.** `derived_job` and `restore_drill` save evidence in `<out>/follow`. `follow_job`
   uses its `--out`. Each poll saves `summary.json`. Check `phase`, `outcome` and `cleanup`
   separately. The outcome can be `succeeded`, `failed`, `gone`, `unread` or `running` at
   `--timeout`. An interruption leaves the investigation open. Exit 5 means the Job succeeded
   but deletion failed or remains unconfirmed. Check the original UID before any further
   action.
5. **Read.** Read the logs below `logs/<pod>/`. A log in `gaps` can miss lines, and a log in
   `mixed` can hold lines of the next run. For a failed Job, `bundle` names the S3 folder of
   the failure bundle. Give reader `exec`, `fetch` and `stop` the same namespace and original
   `--out FOLDER`. Keep `context.json` and `created.json`. Stop only the accepted Pod,
   including after an interruption. Report any unconfirmed cleanup.
6. **Report.** Give the result to us in Pacific time, and update the TODO item.

## Follow intervals

Give `follow_job`, `derived_job run` or `watch_first_runs` an estimate with
`--expected-duration SECONDS` when available. Otherwise the follower uses the median of 5 to 20
comparable successes observed in 30 days. Check `duration_source` and
`expected_duration_seconds` in the Job summary. The local history matches the context, verified
caller, namespace, owner UID or Job name, manual run flag and Job specification. It stores only
hashes, times and durations in `~/.cache/nrp-access/durations.sqlite3` or the directory in
`NRP_ACCESS_CACHE`.

The initial intervals are two minutes for unknown runtimes or runs under ten minutes, three
minutes for runs under one hour and five minutes for longer runs. An idle read increases the
interval by one step. Progress restores the initial interval. A permitted watch on the named
object can wake a fresh UID check sooner. The follower polls if a watch fails or permission is
uncertain. Use `--no-watch` for adaptive polling alone. Use `--poll SECONDS` for a fixed
interval without watches. Log and event deadlines still apply. The default capture interval is
300 seconds.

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
  low". Wait for runs to end or use an approved read in a running workload. Never route around
  the webhook with a wrapper Job.
- `derived_job` and `restore_drill` read the source with `git show REV:PATH`. Commit an edit of
  the source first, or give `--ref`. To copy a workload of `mcp` or `coder`, give `derived_job`
  the option `--repo ../mcp` or `--repo ../coder`.
- Use `--investigation-open` while diagnosis needs the Job. This blocks even
  `--delete-on-success`. For an existing or scheduled Job, cleanup also requires the approved
  `--cleanup-uid UID`. A manual create uses its accepted UID. Delete only after approval,
  success, a saved summary and a UID match. A failed Pod, failed read or unresolved finding
  blocks cleanup. Keep the Job while an archive is pending. Read the archive with
  `python3 -m k8s.failure_logging.read_bundles`.
- Check `unresolved` against other sources. `capture_limits` includes proven losses of logs
  older than the previous restart. A permanent limit alone does not keep an investigation open.
  Never rerun a workload to replace lost evidence.
- Review a finished or interrupted capture offline with
  `python -m k8s.jobs.follow_job review FOLDER --finding ID --resolution permanent --reason TEXT`.
  Use the actual finding ID and give `--pod-uid UID` and `--interval TEXT` when known. Keep
  uncertain findings `pending`. Use `permanent` only for a proven loss. Use `recovered` when
  another source fills the gap.
- Use `review FOLDER --close --reason TEXT` only after you finish diagnosis and resolve all
  pending items. Read the latest file in `reviews/`. Review preserves the capture and never
  deletes a Job.
- A secret comes from the Secret references of the source. `derived_job` refuses an option such
  as `--token=x` in a new command word. `reader_pod --s3` gives the read-only keys, and
  `--s3 write` the keys that write.
- An unscheduled Pod has no start time, so its deadline never ends it. Stop a reader that did
  not start.
- Work Pods prefer `us-west`. Give `reader_pod --require-west` only for bulk I/O on a West
  CephFS claim.
