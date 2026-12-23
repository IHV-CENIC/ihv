# Node exclusion review on December 23

Seven records were due on December 23. One goes, and six stay with new review dates.

## Time rule

A release of an `unstable` record needs at most 10 not-Ready minutes in seven days, none in the
last 72 hours. [`state.py`](state.py) read Prometheus at 00:39 UTC.
[State](state-prelim-0040.json) [`minutes.py`](minutes.py) lists each not-Ready minute from a
1-minute range read. [Minutes](not-ready-minutes-0040.txt) The earliest pass assumes no new
fault.

| Node                           | Class         | Minutes | Last not Ready (UTC) | Earliest pass (UTC) |
| ------------------------------ | ------------- | ------: | -------------------- | ------------------- |
| `hcc-chase-shor-c4709.unl.edu` | unstable      |      17 | December 21, 12:35   | December 25, 01:43  |
| `hcc-nrp-sec-c1109.unl.edu`    | unstable      |       8 | December 22, 07:49   | December 25, 07:49  |
| `k8s-haosu-11`                 | workload      |       2 | December 18, 21:56   | passed              |
| `k8s-haosu-12`                 | unstable      |      31 | December 22, 23:01   | December 29, 00:44  |
| `k8s-haosu-23`                 | workload      |       0 | none at 1 minute     | passed              |
| `nrp-01.laccd.edu`             | unstable, gpu |      14 | December 22, 17:32   | December 25, 17:32  |
| `prp-gpu-2.t2.ucsd.edu`        | unstable      |      39 | December 22, 21:46   | December 26, 07:10  |

The five `unstable` records stay. Each gets its earliest pass as the review date, which puts
three in the December 25 review. `nrp-01.laccd.edu` had 4 new minutes on December 22, so the
03:54 UTC recheck of December 23 cannot pass. The subquery count of `state.py` gives
`k8s-haosu-23` 1 minute, near 01:13 UTC on December 20, which the 1-minute range read misses.

## Workload probes

A `workload` record stays until the held workload passes on the node. `k8s.nodes.native_probe`
ran three rounds of pinned copies of the live CronJob templates. The autoscaler keeps no state,
so a copy makes the same scaling decision as the live run. Each copy sent no message.

| Round | Workload                        | `k8s-haosu-11` | `k8s-haosu-23`             |
| ----: | ------------------------------- | -------------- | -------------------------- |
|     1 | `cvat-import-worker-autoscaler` | Complete, 23 s | Complete, 24 s             |
|     2 | `cvat-import-worker-autoscaler` | Complete, 5 s  | Complete, 14 s             |
|     3 | `cvat-import-worker-autoscaler` | Complete, 4 s  | `DeadlineExceeded`, exit 0 |
|     1 | `map-postgis-tls-health`        | not held       | Complete, 32 s             |
|     2 | `map-postgis-tls-health`        | not held       | Complete, 4 s              |
|     3 | `map-postgis-tls-health`        | not held       | Complete, 3 s              |

The times give the container start after Pod creation. Each autoscaler copy read an empty queue
and changed no replica count. [Probes](probes/)

In round 3 the autoscaler container on `k8s-haosu-23` started at 00:49:41 UTC and exited 0 at
00:49:53. The Pod stayed `Running`, because the kubelet could not stop its sandbox:
`KillPodSandbox` reached its RPC deadline at 00:54:26 and again at 00:56:26. So the Job reached
its 300-second deadline.
[Events](probes/autoscaler-r3/autoscaler-probe-qez2q-1-kwcw2-events-final.json) The bridge Pod
that `k8s-haosu-09` could not stop on December 20 had the same kind of fault.

## Decision

`k8s-haosu-11` passed every round, so its record goes. It leaves the `cvat-autoscaler` profile,
the only profile that it held. `k8s-haosu-23` keeps all three holds. The sandbox fault does not
depend on the workload, so three passes of the TLS check do not show that the node can run it.
A build copy would push an image, so the `ml-build` hold still has no probe. Its review is on
December 30.

`make cluster-nodes-sync` removed the host from
`vision/cvat/k8s/cvat-import-worker-autoscaler.yaml` and from the placement alert rule. No
other list changed, and the other hosts kept their order. `cluster_node_exclusions check`
passed, and 692 tests in `tests/k8s/nodes` and `tests/k8s/monitoring` passed after we updated
the autoscaler test, which named `k8s-haosu-11`.

The live CronJob keeps its older list, which still excludes `k8s-haosu-11`, until we apply its
manifest. An old list does not fail the weekly drift review.

## Publish

At 01:01 UTC `k8s/nodes/publish_node_exclusions.sh` published the registry to the
`ihv-node-exclusions` ConfigMaps in `ihv-cenic` and `nrp-thingsboard`. [Publish](publish.log)
and the earlier ConfigMaps in `configmap-before-*.yaml`.

[`update_registry.py`](update_registry.py) changed only these seven records.

## Hub and proxy lists

The class rollout of December 22 did not restart `hub` or `proxy`. Their restart CronJobs set
each hostname list to the published registry in the same patch as the restart. Before the
restarts, `proxy` excluded 11 hosts and `hub` 12, against 36 in each of their profiles.
[Before and after](hub-proxy/)

| Deployment | Restart Job (UTC)                       | Lists after the restart                   |
| ---------- | --------------------------------------- | ----------------------------------------- |
| `proxy`    | `jhub-proxy-restart-29966520`, 02:00:13 | `core-services`, 36 hosts, equal          |
| `hub`      | `jhub-hub-restart-29966580`, 03:00:15   | 36 hosts equal, and 1 old host            |

The `proxy` Pod started at 02:00:35 on `exp-19-09.sdsc.optiputer.net`, and the `hub` Pod at
03:05:39 on the same node. Neither profile excludes that node.

The `hub` Pod has two hostname lists, for `jupyterhub-hub` and `core-services`, which hold the
same 36 hosts. The restart set one of them. The other still holds only
`ren-gp-argo-01.madren.org`, the old hold that no record explained. The restart matches each
live list to the profile that it is most like, and this list is like neither, so the restart
left it. So `hub` avoids one host more than the repo. `live_drift` reports the `jupyterhub-hub` list as
missing and the old list as matching no profile, so the weekly drift review shows it. The
restart replaces only the lists that it can tie to a profile, so it cannot fix this one. Only
a Helm upgrade of JupyterHub writes that list.
