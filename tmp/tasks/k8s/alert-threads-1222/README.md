# Alert threads (December 22, 2026)

We keep each alert in one email conversation and, later, in one Slack thread. The TODO item is
"Make each alert one email thread and one Slack thread".

## Data before the change

The last 1000 deliveries in the alert audit database (December 7 to 22) held 455 recovery, 451
failure, and 94 digest messages. A recovery had another subject than its failure, for example
`... failed exit 1` and `... recovered`, so Gmail split each incident in two. The same failure
of one identity on different days had the same subject, so separate incidents stacked. Three
identities flapped most:

| Identity                                                       | Failures | Recoveries |
| -------------------------------------------------------------- | -------: | ---------: |
| `external-cluster-monitor` `prometheus-email-bridge-freshness` |       82 |         83 |
| `IHVChirpStackArchiveBackupStale`                              |       68 |         69 |
| `IHVWorkloadMemoryCritical` on `thingsboard-native-postgres-1` |       44 |         44 |

The digest title held the window time and the series count, for example
`Alert digest 07:00 PST: 3 warning alerts`. Digests at the same hour stacked, and the others
did not.

## Design

`k8s/alerting/threads.py` holds the rules. `k8s/alerting/delivery.py` applies them.

- A subject has no status word. The old subject text moves to the first body line, so the
  conversation list still shows the status.
- A critical message opens a thread with a subject unique to its first message:
  `<prefix> <type>/<name> since Dec 22 13:05 PST`. Times are Pacific.
- A recovery always continues the thread of its failure.
- A critical failure less than 24 hours after the last recovery continues the thread. A
  flapping alert therefore stays in one conversation. After 24 hours without a failure, the
  next failure opens a new thread.
- A warning message keeps the generic subject `<prefix> <label>` and always continues its
  thread. The Prometheus digest is the only warning sender. Its title is now the constant
  `Warning alert digest`, and the old title is its first body line.
- Each continued message has `In-Reply-To` (the last message) and `References` (the first and
  the last message).

The thread is stored in the transition record as `thread`: `{"subject", "root", "last"}`.
`record_status` keeps the field. We chose the transition state and not the alert audit
database, because the sender reads and writes that state in each delivery already. A record
from before the change has no thread, so its next message opens a new thread.

The severity comes from the sender. All transition messages are critical, because the
Prometheus bridge sends only `severity="critical"` series at once. The digest sets `warning`.

### Size of the bridge state

The bridge state annotation on `nrp-thingsboard/ihv-prometheus-alert-email` was 67,688 bytes
(zlib and base64) for 726 KB of JSON: 528 transition records and 653 Slack records. A thread
adds about 250 bytes of JSON to a record that sends email. The Kubernetes limit for all
annotations of an object is 256 KiB, so the growth is safe.

17 of the 528 bridge identities differ only in the `instance` label of kube-state-metrics. A
restart of kube-state-metrics gives a series a new identity, and so a new thread. We do not
change the identity in this task.

## Slack

Slack incoming webhooks post a message but do not return its `ts`, so a sender cannot reply to
its own post. A thread needs a Slack app bot token with `chat:write`. The `ihv-failure-slack`
Secrets in `ihv-cenic` and `nrp-thingsboard` hold only `SLACK_WEBHOOK_URL`,
`SLACK_ALERT_CHANNEL`, and `SLACK_WORKSPACE` (key names checked on December 22).

`k8s/alerting/webhook.py` now has a second Slack route. When `SLACK_BOT_TOKEN` is set, it posts
through `chat.postMessage` to `SLACK_ALERT_CHANNEL`. `SLACK_WEBHOOK_URL` stays the on and off
switch, so a probe copy that blanks it stays silent with a token too.
`threads.continues_thread` decides for email and Slack, so both follow one rule. The Slack
channel record keeps `thread: {"ts"}` of the first post. A failure or a digest that continues a
thread uses `reply_broadcast`, so it also shows in the channel. A recovery stays in the thread.
Without a token, the webhook route is unchanged. The setup steps are in "Slack threads" in
`k8s/FAILURE_LOGGING_IMPLEMENTATION.md`.

## Review

Two reviewers read the frozen diff of 89e55d26d and 1a2f2ed5f (sha256 `47e67359…`). Changes
from their findings:

- A recovery without a stored thread, such as an incident open at the rollout, now names the
  recorded failure start in its subject, not the recovery time.
- Slack digest replies use `reply_broadcast`, so a digest after the first still shows in the
  channel.
- A blank `SLACK_WEBHOOK_URL` keeps Slack off with a bot token.
- The thread test checks that the three Message-ID values are distinct and well formed.
  `deliver_alert` sets the Message-ID from the audit record before the send.
- A Slack digest without `SLACK_ALERT_CHANNEL` prints one warning and changes no state.
- Docstrings, `DIGEST_TITLE` in `__all__`, `Severity` types, and one shared route helper.

Kept as they are, with the reason:

- A recovery after the rollout does not rebuild the old `failed exit N` subject of a failure
  sent before it. On December 22, the bridge state held one failing record.
- Gmail keeps at most 100 messages in one conversation. Six digests a day start a new digest
  conversation about every 17 days.
- When the state write fails after SMTP accepts a failure, the thread is not stored, and the
  next failure opens a second thread. The delivery order is unchanged, and the audit outbox
  replays only the audit record.
- A Slack error that does not clear, such as `invalid_auth`, gets the three digest attempts.

## Verification

Test first: `tests/k8s/alerting/test_threads.py` failed on the missing module, and three sender
tests failed on the old subjects. After the change:

- `pytest tests/k8s/alerting tests/k8s/monitoring/test_prometheus_alert_digest.py`: 160 passed.
- `pytest -n 8 tests/k8s tests/sensors/chirpstack tests/storage/scripts/mac_watchdog`: all
  passed after `k8s/alerting/threads.py` joined the failure-runtime asset list.
- `make lint` in a clean worktree at the email commit 89e55d26d: passed.
- Slack, test first: the five tests in `tests/k8s/alerting/test_slack_threads.py` failed before
  the Web API route. After it, the same wider run passed with 2099 tests.
- Review fixes, test first: the failure-start test, the blank-webhook test, and the digest
  broadcast test failed before the fixes. After them, `tests/k8s/alerting` and the digest tests
  passed with 168 tests.

## Rollout

The sender ships in the failure-runtime image. Its digest is pinned in 42 places in 33
manifests of this repository and the mcp repository. The Mac external monitor and the archive
watchdog run installed copies. The rollout follows "Deployment Steps" in
`k8s/FAILURE_LOGGING_IMPLEMENTATION.md`. We approved it on December 22. The files are in
[rollout/](rollout/).

### Image

Pipeline 99553, job 213525, published
`ihv-failure-runtime@sha256:4b7e7e8e0c9785cddb1363e8b1734ea723643d4d7c4b9399fb5fa33d57b489a4`
from commit 13ffa403b at 22:14 UTC. The image before it was `94a67d78`, from 0419ab22f. Other
runtime inputs changed between the two commits too:

- `k8s/nodes/cluster_node_exclusions.py` (90bcb335f) builds the profile lists from the node
  classes. With the live ConfigMap `ihv-node-exclusions`, the 13ffa403b code builds the same
  lists that the archive stores, for all 36 profiles.
- `sensors/thingsboard/mirror_refresh.py` changed only in its docstring.
- `k8s/images/failure-runtime-sources.list` changed only in its order.

### Probes

The probe Pod (`probe.py`) ran the Bash, Python, and rclone wrappers and a thread container on
the new image at 22:17 UTC. The wrapper output is the same as on `94a67d78`
(`probe-94a6-log.txt` and `probe-4b7e-log.txt`). The thread container sent a failure, a repeat,
a recovery, and a new failure to a fake SMTP server:

- The repeat sent no mail, because the alert was already failing.
- The three mails have one subject: `[probe] job/alert-thread-probe since Dec 22 14:17 PST`.
- The first body lines are `... failed`, `... recovered`, and `... failed`.
- Each later mail replies to the mail before it, and `References` starts at the first mail. The
  three `Message-ID` values are distinct.

The exclusions probe Job read the live `proxy` Deployment with the new image at 22:18 UTC. It
printed a patch that sets the `proxy` host list from 11 to 36 hosts. The `0419ab22f` code
prints the same patch, byte for byte, from the same saved ConfigMap and Deployment. Thus the
patch is the node-class change that waits for the 03:00 UTC restart of `proxy`. It is not a
change of the image.

### Delivery validation

The Job `alert-thread-validation-4b7e` ran the email bridge with `--validate-delivery` and the
new image in `nrp-thingsboard` at 22:18 UTC. It sent one failure and one recovery to our three
addresses, and it exited 0. The pair shares one temporary state file, so the recovery replies
to the failure. Gmail must show the two mails as one conversation.

### Pins and apply

- `python3 -m dev.tools.image_pins update` moved 40 references in 31 files. The test pin
  `QUALIFIED_RUNTIME_IMAGE` moved too.
- `apply_runtime_pin.py` found no held object. From 22:20 to 22:21 UTC it applied 30 CronJobs
  and the `ihv-purpleair-sync` Deployment, after `kubectl diff` showed only their image lines.
  The new `ihv-purpleair-sync` Pod became Ready on `rci-tide-gpu-06.sdsu.edu`.
- The live `ihv-sort-unsorted-nightly` CronJob comes from a template. `kubectl set image`
  changed only its `install-runtime-scripts` image (`sorter-before.yaml` and
  `sorter-after.yaml`).
- One-off Jobs and templates take the pin at their next submission.
- mcp commit b45cc8d pins `ihv-mcp-restart` and `qdrant-restart`. We applied only these two
  CronJobs at 22:22 UTC.
- After the apply, 34 live CronJobs and Deployments in `ihv-cenic` and `nrp-thingsboard` use
  `4b7e7e8e`, and none use `94a67d78`.

### Mac Studio

From 22:24 to 22:25 UTC we ran `make ihv-external-cluster-monitor-deploy` and
`storage/macos/deploy_mac_watchdog.sh`. A checksum audit of both installed bundles then found
no difference from the repository. Both agents last exited 0. We did not run
`sensors/chirpstack/deploy_local_archive.sh`, because it reinstalls the Docker archive. The
watchdog deploy updates the bundle that the archive shares.

### Found during the rollout

The mcp checks fail against IHV `origin/main` since 90bcb335f. Our pin change does not cause
this:

- `scripts/check_node_policy.py` calls `sync` without a manifest path. With node classes,
  `sync` reads the registry under the mcp root, which does not exist.
- `tests/test_qdrant_placement.py` wants the 36 `core-services` hosts. `k8s/qdrant.yaml` has 11
  hosts, and the live `qdrant` StatefulSet has 10.

A new Priority item in `TODO.md` holds the repair. An apply of the new list restarts Qdrant and
the MCP API.

### The mcp node-class apply

mcp `243f4be` repaired the script and wrote both lists from the node classes. After our
approval, we applied `k8s/qdrant.yaml` and `k8s/reference-ingest-cronjob.yaml` from that commit
at 00:27:55 UTC on December 23, with `git show HEAD:<path> | kubectl apply -f -`.

Before the apply, `kubectl diff` showed changes in two objects only:

- The `qdrant` StatefulSet list went from 10 to 36 hosts. 28 hosts came in, and
  `bak-hpc2.csub.edu` and `fiona8-1.calit2.uci.edu` went out.
- The `ihv-reference-ingest-nightly` CronJob list went from 4 to 29 hosts.

The results:

- `qdrant-0` was Ready again at 00:28:50 UTC on `nautilus-it-cpu13.fullerton.edu`, its node
  before the apply.
- The MCP API Pod stayed on that node, so we did not restart it. Its required pod affinity to
  Qdrant applies only when the scheduler places the Pod.
- A second diff was empty. The live lists have 36 and 29 hosts.
- From the API Pod, `ihv_chunks` was green with 19,923 points. With the key of the Pod,
  `/health` returned 200, and `/search` returned 3 hits in 1.3 s.
- `src/ihv/smoke_mcp_sse.py` got 401 on `/health`, because it sends no API key. The mcp
  `TODO.md` has a follow-up.

The [mcp-node-classes](mcp-node-classes/) folder has the diffs, the YAML before and after, the
apply log, and the check results.

## Readable subjects

After the validation pair of December 22, we asked for subjects in this form:
`[CRITICAL][IHV][Prometheus] Prometheus Alert Validation - Intentional Delivery Test [timestamp]`.
The validation subject was
`[IHV Prometheus] prometheus-alert-validation/intentional-delivery-test since Dec 22 14:18 PST`.

The new subject has three parts:

1. Labels. The severity comes first, such as `[CRITICAL]` or `[WARNING]`. The labels of
   `ALERT_EMAIL_SUBJECT_PREFIX` follow. We set `[IHV][Prometheus]` for the bridge and the
   digest, `[IHV][Mac Studio][Deadman]` and `[IHV][Mac Studio][Backup Deadman]` for the two
   deadman CronJobs, and `[IHV][ihv-cenic]` for the hub restart. The default is
   `[IHV][<namespace>]`. The Mac monitors use `[IHV][External Cluster]` and
   `[IHV][Mac Studio]`.
2. A readable title from the new `k8s/alerting/titles.py`. It writes the type and the name as
   words, joined by `-`. Known acronyms and brand names keep their case, such as `IHV`, `MCP`,
   `CronJob`, `CephFS`, and `LoRaWAN`. A CamelCase alert name splits into words, such as
   `IHV CronJob Run Failed`. A Prometheus series keeps its label values exact in parentheses,
   because we search for them, and drops UIDs. All 95 alert names of our rules read correctly.
3. For a critical alert only, the time of the first message in brackets, such as
   `[Dec 22 14:18 PST]`.

Examples:

| Alert               | Subject                                                                                                      |
| ------------------- | ------------------------------------------------------------------------------------------------------------ |
| Delivery validation | `[CRITICAL][IHV][Prometheus] Prometheus Alert Validation - Intentional Delivery Test [Dec 22 14:18 PST]`     |
| A CronJob failure   | `[CRITICAL][IHV][ihv-cenic] CronJob - IHV MCP Restart [Dec 22 14:18 PST]`                                    |
| A Prometheus series | `[CRITICAL][IHV][Prometheus] Prometheus Alert - IHV CronJob Run Failed (ihv-mcp-restart) [Dec 22 14:18 PST]` |
| The warning digest  | `[WARNING][IHV][Prometheus] Alert Digest`                                                                    |

Other changes:

- The first body line gives the status in words, such as `Failed with exit code 7: <title>` or
  `Recovered: <title>`. Gmail shows this line in the conversation list. The `Target` line keeps
  the exact `type/name`.
- The digest title is `Alert Digest`, because the `[WARNING]` label now gives the severity.
- A Slack post starts with the same labels and title, without the time, and then `FAILURE` or
  `RECOVERY`.
- An open critical incident keeps its stored subject, so its recovery stays in its old
  conversation. A warning thread continues only while its stored subject equals the new generic
  subject. So the first digest after the rollout opens one new conversation.

Tests: `tests/k8s/alerting/test_titles.py` and `test_notification_subjects.py` are new. The
thread, digest, Slack, and command tests use the new subjects. The 1072 tests of the alert,
monitoring, failure logging, watchdog, and notebook folders pass.

### Image and checks

Pipeline 99615, job 213735, published
`ihv-failure-runtime@sha256:b47af98f4110115a8bee6a9e66f4ef1e9aa12a44a5e7650de0ccffc8c77c7880`
from 2decf8665 at 01:20 UTC on December 23. The two commits after 12960146b change no runtime
input.

The probe Pod ran on the new image at 01:21 UTC. The Bash, Python, and rclone output is the
same as on `4b7e7e8e`. The thread container sent 3 mails with one subject,
`[CRITICAL][probe] Job - Alert Thread Probe [Dec 22 17:21 PST]`. Their first lines are
`Failed: Job - Alert Thread Probe`, `Recovered: Job - Alert Thread Probe`, and `Failed: ...`
again. Each mail replies to the mail before it.

The validation Job `alert-subject-validation-b47a` ran the committed bridge CronJob, with
`[IHV][Prometheus]`, on the new image. At 01:21:44 UTC it sent a failure and a recovery to our
three addresses. The log does not print subjects. From the labels and the send time, the
subject is
`[CRITICAL][IHV][Prometheus] Prometheus Alert Validation - Intentional Delivery Test [Dec 22 17:21 PST]`.
The [subjects](subjects/) folder has the logs and the final specs. The log shows our addresses
as `<address>`.
