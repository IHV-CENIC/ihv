# Node exclusion review on December 25, early evidence

Eleven records are due on December 25. We decide them on that day. This record keeps the
evidence that we gathered early on December 23.

## Time rule preview

`python -m k8s.nodes.review_time_rule --due 2026-12-25` read Prometheus at 01:16 UTC on
December 23. [Rows and minutes](rule-preview-0116.json)

| Node                                   | Class         | Minutes | Last not Ready (UTC) | Earliest pass (UTC) |
| -------------------------------------- | ------------- | ------: | -------------------- | ------------------- |
| `hcc-chase-shor-c4709.unl.edu`         | unstable      |      17 | December 21, 12:35   | December 25, 01:43  |
| `hcc-nrp-sec-c1109.unl.edu`            | unstable      |       8 | December 22, 07:49   | December 25, 07:49  |
| `k8s-chase-ci-07.calit2.optiputer.net` | unstable      |      47 | December 23, 00:27   | December 29, 14:38  |
| `k8s-haosu-03.sdsc.optiputer.net`      | unstable      |       3 | December 17, 04:04   | passes              |
| `k8s-haosu-07.sdsc.optiputer.net`      | workload      |       0 | none                 | passes              |
| `k8s-haosu-09.sdsc.optiputer.net`      | unstable      |       4 | December 22, 08:42   | December 25, 08:42  |
| `nautilus-it-cpu13.fullerton.edu`      | workload      |       0 | none                 | passes              |
| `nrp-01.laccd.edu`                     | unstable, gpu |      14 | December 22, 17:32   | December 25, 17:32  |
| `ry-gpu-08.sdsc.optiputer.net`         | unstable      |     165 | December 23, 00:37   | December 29, 21:45  |
| `suncave-14`                           | unstable      |       0 | none                 | passes              |
| `ucm-fiona01.ucmerced.edu`             | unstable      |     111 | December 22, 07:52   | December 29, 05:44  |

The review of December 25 reads the minutes again. A new fault before then changes a row.

## Early probes on `k8s-haosu-07`

`k8s-haosu-07` holds `map-tls-health` and `cvat-tls-cephfs-health`. From 01:19 to 01:30 UTC on
December 23, `k8s.nodes.native_probe` ran three rounds of pinned copies of each TLS check
there. All six completed with exit 0, and each container started in 1 to 4 s.

| Round | `map-postgis-tls-health` | `cvat-postgres-tls-health` |
| ----: | ------------------------ | -------------------------- |
|     1 | Complete, 2 s            | Complete, 4 s              |
|     2 | Complete, 1 s            | Complete, 3 s              |
|     3 | Complete, 2 s            | Complete, 3 s              |

[Probes](probes-early/) The `map-tls-health` hold can go on December 25 if no new fault comes.
The `cvat-tls-cephfs-health` profile also holds the S3 to CephFS sync, which writes data and
has no safe copy, so that hold stays.

`nautilus-it-cpu13.fullerton.edu` holds only `thingsboard-kafka`. A Kafka broker is a
StatefulSet member with no safe copy, so it has no probe.
