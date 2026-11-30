# Memory warning continuity during a warm exporter gap

The main kube-state-metrics proxy was OOMKilled at 03:28:20 UTC on
November 27. Its restart count increased from 68 to 69 on both
Prometheus replicas. Both Prometheus processes stayed running.

The last complete memory ratios appeared at 03:28:07.417 UTC.
Replica 0 missed three rule evaluations and recovered at 03:30:07.417.
Replica 1 missed two and recovered at 03:29:37.417. Each replica reset
four pending warning timers. The raw memory samples showed the same
Pod UIDs at all 20 missing evaluations. The oldest sample was
55.179 seconds old. The memory ratios ranged from 4.1753 to 17.6908
percent of their requests.

The final candidate's read-only query returned all four warning
candidates at each of the five missing evaluations across both
replicas. The production query returned zero at those times. Both
queries used the same retained data and exact evaluation timestamps.

The proxy was OOMKilled again at 03:46:17 UTC. The restart count
increased to 70. Both replicas missed three evaluations, and all four
timers restarted at 03:48:07.417 UTC. The final candidate retained all
24 missing Pod evaluations in the second read-only replay. The
production query returned zero for each missing evaluation.

- [Live gap and raw data checks](warm-gap-qualified.json)
- [Final candidate and production query comparison](shadow-v5-results.json)
- [Second gap](second-warm-history.json) and
  [second replay](second-shadow-v5-results.json)
- [Query generator](build-shadow-v5.py)

## Candidate validation

The rule saves the last complete Pod UID, request, and container set
for up to two minutes. During a main exporter scrape failure it uses
raw memory samples younger than 75 seconds only when they match the
expected containers for the same UID. When the ordinary ratio
returns, the first evaluation checks that the UID, request, and fresh
raw memory still qualify. The warning keeps its 20 percent threshold
and six-hour delay.

Both independent reviews passed after the regression repairs. Native
Prometheus replay covers recovery, request changes, Pod replacement,
missing or extra containers, stale memory, and snapshot expiry.
The focused checks passed all eight tests. Promtool accepted all 33
rules. The Kubernetes server admitted the guarded dry run.

The full repository gate passed with 7,289 main tests, nine skips, and
172 Dagster tests. A local Prometheus process loaded the exact rule at
its 30-second interval. The same warning timer survived the reload,
an exporter failure, and ordinary ratio recovery.

The existing two-minute cache can conservatively reset a timer if an
init sidecar stops shortly before an exporter gap. A full Prometheus
restart with a longer data gap still needs separate qualification.

- [Initial failing regression](red.log) and
  [recovery regressions on the preceding candidate](review-v5-red.log)
- [Final focused checks](review-v5-focused.log) and
  [reviewed diff](review-v5.patch)
- [Full gate](full-v5.log) and [local reload](local-production-reload.log)
- [Guarded patch](guarded-patch-v5.json) and [server dry run](admitted-v5.json)

## Live rollout

The Kubernetes API accepted the guarded patch at 03:58:54 UTC.
The native readback matches the reviewed candidate. Both Prometheus
replicas evaluated all seven changed or new rules by 04:00:07 UTC.
Each retained all four warning timers from 03:48:07.417 UTC.
The full rule group ran in 1.70 seconds on replica 0 and 0.56 seconds
on replica 1. The observer sampled both replicas through the first
natural exporter gap after rollout.

- [Native readback](native-readback-v5.json) and
  [both replicas' live evaluation and timers](verified-loaded-v5.json)
- [Two-hour observer](watch-rollout-memory.jsonl)

## First natural exporter gap

The main kube-state-metrics proxy was OOMKilled at 04:39:19 UTC on
November 27. Its restart count increased from 70 to 71. Both
Prometheus processes stayed up. The live rule still matched the
deployed candidate.

Both replicas recorded their last ordinary ratios before the gap at
04:39:07.417 UTC. Replica 0 used the fallback for three evaluations
per Pod and recovered at 04:41:07.417. Replica 1 used it for two and
recovered at 04:40:37.417. Across all 20 fallback evaluations the
ratios ranged from 4.198 to 17.714 percent. All four Pod UIDs and
requests matched through recovery.

Both replicas recorded each warning at every rule evaluation. All
four timers kept their 03:48:07.417 UTC start through the gap and
recovery. This completes the live short-gap check. The proxy OOM
investigation and full replica restart qualification remain open.

- [Exact evaluations, UIDs, and timers](first-natural-gap-0441.json)
  and [exporter restart history](post-rollout-0441-history.json)
- [Live production rule](native-v5-during-first-gap.json) and
  [native evaluation check](qualify-native-gap.py)
