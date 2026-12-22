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
`k8s/FAILURE_LOGGING_IMPLEMENTATION.md` and waits for our approval.
