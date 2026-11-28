# IHV - TODO Tasklist

## Pending

### Urgent

- [x] Keep the Central backup off `pas.minn.net.internet2.edu` while the registry timeout is
      investigated. The live Central schedule and review registry carry the scoped hold. Retain
      the December 2 review. See the
      [placement checks](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/README.md).
- [x] Verify Prometheus replica 1 recovery after its November 27 02:10 UTC outage. Both named
      replicas answered from two nodes. A later scheduled bridge Job cleared the outage state.
      SMTP accepted one outage and one recovery email. Both replicas and the public endpoint
      matched the 02:11 UTC West backup. See the
      [recovery and monitoring checks](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/README.md).

- [x] Verify the 02:21 UTC Central backup after the PAS placement hold. The Job completed at
      02:21:25 UTC on `hcc-nrp-shor-c5925.unl.edu`. A separate reader verified both private
      versions. A local restore matched both table fingerprints. Both named replicas and the
      public endpoint matched the native time. See the
      [native backup and restore checks](tmp/tasks/dev/priority-waits-0221-20261127-2jMXYX/README.md)
      and [recovered monitoring](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/README.md).

<!-- working-on: Restore reliable alert delivery and recover the November 18 failed scheduled work. -->

- [/] Restore reliable alert delivery and recover the November 18 failed scheduled work. Stop
  repeated false transitions without losing real failures or notification state. Qualify
  consistent Prometheus reads, Central backups, East artifact copy, reference ingestion and the
  East shared-media seed. Central backups, the East artifact copy and reference ingestion pass
  native verification for the original failures. The later Central artifact copy also passed
  independent readback. The East shared-media seed still needs its full receipt and readback.
  The alert bridge now uses 256 MiB after three recent OOM kills. The next three scheduled Jobs
  passed. The November 24 audit found 159 SMTP acceptances. Each of the 20 terminal Job UIDs
  received one alert. The Mac monitor sent eight bridge freshness failure and recovery pairs.
  Two retained bridge Pods logged diagnostic capture timeouts during the last failure period.
  The latest bridge run passed and the capture queue was empty. The packaged collector now
  reports the last known stage after a timeout. GitLab job 198644 published the image. The
  published image passed a Kubernetes smoke test at the existing 45-second deadline. The live
  bridge and its manifest use the new digest. The 21:40 Pacific scheduled Job completed on that
  digest and reconciled 135 firing alert series. The November 25 audit matched all 109 firing
  Job alerts to native failures, saved acknowledgments, capture receipts and one SMTP
  acceptance each. All 160 saved UID acknowledgments match that audit snapshot. The 15:57
  Pacific comparison added one Splat preflight failure. Its UID has one acknowledgment, one
  capture receipt and one SMTP acceptance. A corrected fixture passed on the same image. Shared
  Prometheus repair and the East seed remain open. Preserve failed evidence, stored versions
  and storage holds. See the
  [04:44 UTC alert recheck](tmp/tasks/dev/terminal-alert-recheck-20261125-A6NCKY/README.md),
  the [new terminal Job check](tmp/tasks/dev/urgent-alert-drift-20261125-UW8qyb/README.md), the
  [UID and delivery audit](tmp/tasks/dev/urgent-delivery-20261125-XQgHq7/README.md), the
  [rollout evidence](tmp/tasks/dev/urgent-rollout-20261124-mhQVHF/README.md#bridge-runtime) and
  the [release check](tmp/tasks/dev/urgent-release-20261124-aYGkmH/README.md#bridge-runtime)
  and the
  [capture check](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#capture-timeout)
  and the
  [latest audit](tmp/tasks/dev/urgent-followup-20261124-eptj7m/README.md#alert-delivery) and
  the
  [delivery audit](tmp/tasks/k8s/health-recovery-2026-11-18/followup-delivery-20261123-D3Z7vp/README.md).
  - [x] Audit the 17:17 UTC terminal Job alerts and the 12 recently retired Jobs. Both replicas
        and the public endpoint agreed on 55 firing Jobs. Each matched a native UID and one
        accepted failure email. All 12 retired UIDs kept their acknowledgments and had no new
        deliveries. See the
        [alert and archive checks](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/README.md).
  - [x] Verify the first West alert-audit backup after the database resize. The natural Job
        completed at 17:11:29 UTC. A separate reader verified both exact private object
        versions. Both named replicas and the public endpoint matched the native time. See the
        [scheduled backup and readback](tmp/tasks/dev/urgent-recheck-1706-8kB0PZw7/west-1711/README.md).
  - [x] Verify the first Central alert-audit backup after the database resize. The natural Job
        completed at 17:21:16 UTC. A reader on a separate node verified both private object
        versions. All three monitoring routes matched the native time. See the
        [Central backup and readback](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/central-1721/README.md).
  - [x] Verify the first East alert-audit backup after the database resize. The natural Job
        completed at 17:31:19 UTC. A separate reader verified both exact private object
        versions. All three monitoring routes matched the native time. West, Central, and East
        now have verified post-resize backups. See the
        [three-region verification](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/east-1731/README.md).
  - [x] Audit the 09:17 UTC terminal Job alerts and the 09:21 UTC Central backup. Both named
        replicas and the public endpoint agreed on 60 firing Jobs. Each had one accepted email,
        as did seven retired Jobs. The bridge had zero pending UID deliveries. The scheduled
        backup completed at 09:21:20 UTC. An independent reader verified both private object
        versions. See the
        [alert and backup checks](tmp/tasks/dev/terminal-audit-native-0917-seLVVBMI/README.md).
  - [x] Verify the 09:31 UTC East alert-audit backup. The native Job completed at 09:31:23 UTC.
        An independent reader verified both private object versions and the two table
        fingerprints in the receipt. Both named replicas and the public endpoint matched the
        native time. See the
        [exact readback and monitoring](tmp/tasks/dev/east-audit-0931-VxmTH0cs/README.md).
  - [x] Recover the failed 11:21 UTC Central alert-audit backup and verify the 11:31 UTC East
        backup. DNS lookups failed on one node. Fresh checks recovered, and the manual Central
        Job passed at 11:45:30 UTC. Independent readers verified both private object versions
        in each region. The next Central Job completed on schedule at 12:21:19 UTC. An
        independent reader verified both private versions. Both named replicas and the public
        route matched the completion. See the
        [scheduled Central backup and readback](tmp/tasks/dev/central-audit-1221-2hyvcZn8/README.md)
        and the
        [backup recovery and readback checks](tmp/tasks/dev/central-node-dns-1143-5iT3OqnB/README.md).
  - [x] Audit the current PurpleAir and InfluxDB alert deliveries. All three monitoring
        endpoints showed the same ten firing alerts. Each current interval has one SMTP
        acceptance. Both Pacific attachment timers restarted after a proxy OOM kill. The
        attached volumes and five incomplete placement groups persisted in the samples. See the
        [alert delivery and Pacific timer checks](tmp/tasks/dev/urgent-alert-delivery-1153-QiB96J14/README.md).
  - [x] Keep the CVAT autoscaler off the node with startup and sandbox cleanup timeouts. The
        live registry and CronJob carry the scoped hold. The next scheduled Job completed at
        12:56:16 UTC on another node. Review the hold on December 2. See the
        [CVAT placement and next run](tmp/tasks/dev/cvat-deadline-1251-F1Q8lRpD/README.md).
  - [x] Verify the 12:31 UTC East alert-audit backup. An independent reader verified both
        private object versions. Both named replicas and the public endpoint matched the
        12:31:24 UTC completion. See the
        [East backup and monitoring proof](tmp/tasks/dev/east-audit-1231-2jUheX6h/README.md).
  - [x] Verify the 13:31 UTC East alert-audit backup. An independent reader verified both
        private object versions. Proxy OOM kills interrupted monitoring. All three routes
        matched the native success by 13:35:12 UTC. Both Pacific attachment timers reset during
        the same monitoring gaps. See the
        [East backup and exporter checks](tmp/tasks/dev/east-audit-1331-GRwwSAdY/README.md).
  - [x] Verify the 13:21 UTC Central alert-audit backup. The scheduled Job completed at
        13:21:18 UTC. A reader on a different node verified both private object versions and
        the archive hash. Both named replicas and the public route matched the native
        completion by 13:23:47 UTC. See the
        [Central readback and monitoring](tmp/tasks/dev/central-audit-1321-Auo3yi5Y/README.md).
  - [x] Restore the November 28 01:31 UTC East audit backup. The isolated restore matched both
        tables. Three OOM kills in the replacement metrics proxy interrupted both replicas. The
        recorded backup time persisted. Native and raw monitoring results matched again by
        01:59 UTC. See the
        [restore and scrape checks](tmp/tasks/dev/east-audit-0131-20261128-iLuy3Ecb/README.md).
  - [x] Verify the 03:31 UTC East audit backup. The original Job completed at 03:31:29 UTC. A
        separate reader verified both private versions and restored both tables. Both named
        replicas and the public endpoint matched the native completion. See the
        [restore and monitoring evidence](tmp/tasks/dev/east-audit-0331-20261128-RXKRlBtc/README.md).
  - [x] Restore the November 28 02:11 UTC West audit backup. The native Job completed at
        02:12:01 UTC. The isolated restore matched both tables and recovered 6,073 audit
        events. Both named replicas and the public route matched the native completion at 02:13
        UTC. See the
        [exact restore and monitoring checks](tmp/tasks/dev/west-audit-0211-20261128-uXpCbLgn/README.md).
  - [/] SKIP: Deploy the Pacific attachment alert continuity guard in the shared rule. Both
    replicas reset both claim timers during proxy OOM gaps. The candidate retained all 36
    missing claim samples and resolved actual mounted or removed claims in tests. The
    monitoring owner needs to apply and verify the shared rule. See the
    [Pacific rule replay](tmp/tasks/dev/attachment-rule-1337-wQzy5keA/README.md).
  - [/] SKIP: Apply the terminal phase guard to the shared waiting rule. The 09:19 UTC bridge
    Job failed before the main container started. Both replicas still reported the retained Pod
    as waiting. The maintained rule guard removed that result in both live replays. Both
    replicas kept the failed Job metric. On November 28 both replicas still loaded the original
    rule and marked two failed CI Pods as pending. The candidate removed both waiting results
    and kept the Job failure. See the
    [current replay](tmp/tasks/dev/replacement-proxy-0210-20261128-Izk9w6T3/proof.json). The
    project account cannot patch the shared rule. See the
    [live replay and native failure](tmp/tasks/dev/urgent-1316-goBW1gBt/waiting-alert.md).
  - [x] Verify the 14:21 UTC Central alert-audit backup. The Job completed at 14:21:19 UTC. A
        reader on a separate node verified both private object versions with zero writes. Both
        named replicas and the public endpoint matched the native completion. See the
        [Central backup and monitoring checks](tmp/tasks/dev/central-audit-1421-tSZftupL/README.md).
  - [x] Verify the 16:21 UTC Central alert-audit backup. A reader on a separate node verified
        both private object versions with zero writes. All three monitoring routes matched the
        native completion at 16:25:17 UTC. See the
        [Central backup and independent checks](tmp/tasks/dev/central-audit-1621-jN8PfCIf/README.md).
  - [x] Verify the 14:31 UTC East alert-audit backup. The Job completed at 14:31:28 UTC. An
        independent reader verified both private object versions and checked both fingerprint
        fields in the receipt. Both named replicas and the public endpoint matched the native
        completion. See the
        [East backup and monitoring checks](tmp/tasks/dev/east-audit-1431-v8zlUYQP/README.md).
  - [x] Verify the 16:31 UTC East alert-audit backup. Both private object versions passed
        independent readback with zero writes. All three monitoring routes matched the native
        completion at 16:39:09 UTC. See the
        [East backup and independent checks](tmp/tasks/dev/east-audit-1631-Ws5dlyhg/README.md).
  - [x] Restore InfluxDB access after the 14:15 UTC snapshot failures. The primary recovered on
        another node with its original claim. Both 16:15 snapshots passed exact readback. The
        16:10 and 16:20 collectors wrote to both sinks. Each of the last two snapshot failures
        received one failure and one recovery SMTP acceptance. See the
        [native, node, and alert checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md).
    - [x] Audit delivery for the two snapshot failures and the collector failure. The three
          monitoring routes agreed on all three alerts. The delivery history shows one SMTP
          acceptance per alert. See the
          [scheduled failure deliveries](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1434.json).
    - [x] Verify the newest retained snapshots after both failed schedule pairs. The 14:37 UTC
          West and Central readers passed. Both read the same 14:00 UTC snapshots. The four
          later writer Jobs failed. See the
          [exact snapshot stamps and Job UIDs](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/verified-1437-prior-only.json).
    - [x] Audit the three new alerts for the InfluxDB watchdog, standby reconciler, and
          PurpleAir stale success. Both replicas and the public endpoint agreed. SMTP accepted
          one email for each of the six firing alerts, including the three earlier failures.
          See the
          [current alert delivery records](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1448.json).
    - [x] Verify delivery for both metadata snapshot stale-success alerts. Both replicas and
          the public endpoint agreed on eight firing alerts. SMTP accepted one email for each
          alert. See the
          [eight delivery records](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1453.json).
    - [x] Verify the PurpleAir observation gap through 15:00 UTC. Both public PM2.5 series lack
          nine timestamps. ThingsBoard retained eight observations with all 25 fields and
          matching source hashes. The primary and both replicas lack the sensor identity point
          at 14:18:15 UTC. See the
          [collector, public, and stored-value checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1500-utc-client-paths-and-observation-gap).
    - [x] Stage the eight PurpleAir observations that match their source hashes. A read-only
          ThingsBoard query supplied all 25 fields for each observation. The maintained sink
          rendered eight lines with the exact timestamps in an offline check. The 14:18:15 UTC
          observation still needs its original source. See the
          [staged payload proof](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/purpleair-staged-proof-1513.json).
    - [x] Audit the two failed snapshot checks and collector scheduling at 15:20 UTC. Both
          readers rejected the retained snapshots as stale. SMTP accepted one email per firing
          alert across all ten identities. The 15:10 collector reached its deadline during the
          initializer image pull. Its terminating Pod delayed the 15:20 start. Both 15:15
          snapshot writers also failed. See the
          [native and alert checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#snapshot-checks-and-collector-scheduling-at-1520-utc).
    - [x] Verify the delayed 15:20 collector run and stage its two affected observations.
          ThingsBoard retained all 25 fields with matching source hashes. Both public PM2.5
          series lacked both timestamps. The offline sink check passed. See the
          [catch-up run and payload proof](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#delayed-1520-utc-run-and-staged-observations).
    - [x] Verify collector and snapshot writer recovery after the primary Pod replacement. The
          original 50 GiB claim remained Bound. The 15:30 collector wrote to both sinks, and
          both snapshot writers completed. Both public PM2.5 series returned the new
          observation. See the
          [replacement and recovery evidence](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1530-utc-writer-and-collector-recovery).
    - [x] Verify the 15:30 UTC snapshots and the observation gap on the primary. Both 15:37 UTC
          readers verified the exact new snapshot stamps. The primary returned two control
          observations and lacked all eleven timestamps in the gap. See the
          [snapshot readback and primary query](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1537-utc-readback-and-primary-gap).
    - [x] Keep future alert email Jobs off the node with runtime cleanup timeouts. The live
          registry and CronJob match the maintained placement. The original Job kept its UID
          and spec. Review the hold on December 2 UTC. See the
          [placement and native checks](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/README.md).
    - [x] Restore the alert email schedule after the 15:26 UTC Job reached its deadline. Both
          containers exited zero before the deadline. Removing the stuck Pod record let the
          original Job reach terminal failure. The scheduled Jobs resumed at 15:56 UTC. See the
          [scheduled recovery](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/README.md#scheduled-recovery).
    - [x] Verify recovery delivery for the ten InfluxDB and PurpleAir alerts. The 15:59 UTC
          audit confirmed one SMTP recovery acceptance for each alert. See the
          [delivery audit](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/scheduled-delivery-1559.json).
    - [x] Keep the replacement primary off the node with repeated readiness failures.
          Kubernetes finished its existing eviction. The replacement became Ready on node-2-11
          with the original 50 GiB claim. The rolling update strategy returned to its original
          setting. All eight watchdog checks passed, and both retained 15:45 UTC snapshots
          passed independent readback. See the
          [node change and native checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1600-utc-recurrence-and-replacement).
    - [x] Stage the two observations that reached ThingsBoard during the 16:00 UTC recurrence.
          Both public PM2.5 series lacked both timestamps. The stored fields matched the
          collector hashes and the offline sink check passed. See the
          [stored values and offline check](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#two-more-observations-staged).
    - [x] Verify PurpleAir after the primary moved to another node. The 16:10 collector wrote
          one observation to each sink. Both public PM2.5 series returned that observation. See
          the
          [collector and public checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1610-utc-collector-recovery).
    - [x] Verify both fresh 16:15 UTC snapshots. Standalone readers verified the exact West and
          Central writer stamps and reported zero problems. See the
          [writer and independent reader checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#1615-utc-fresh-snapshots).
    - [x] Compare all thirteen affected PurpleAir timestamps with the replacement primary. The
          query returned three controls and none of the thirteen timestamps before replay. See
          the
          [primary and staged records comparison](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/primary-gap-staged-comparison-1615.json).
    - [x] Verify both scheduled 16:37 UTC readers after the primary moved. The readers verified
          the exact West and Central 16:30 stamps. The watchdog and standby reconciler also
          completed. See the
          [writer and scheduled reader checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/verified-1630-1637.json).
  - [x] Recover the thirteen PurpleAir observations missed during the InfluxDB outages. The
        retained Kafka messages supplied the 14:18:15 UTC point and matched its source hash.
        InfluxDB accepted one replay for the thirteen absent timestamps. A separate primary
        query matched all thirteen hashes, and both public PM2.5 series returned all thirteen
        timestamps. See the
        [source, replay, and readback checks](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/recurrence-1420.md#exact-replay-of-all-thirteen-observations).
  - [x] Verify the 15:11 UTC West alert-audit backup. The independent reader verified both
        private versions and the archive hash. All three monitoring routes matched the native
        completion by 15:13:39 UTC. See the
        [West backup and monitoring checks](tmp/tasks/dev/west-audit-1511-RNorhiU5/README.md).
  - [x] Restore the exact 15:11 UTC West backup in an isolated local PostgreSQL instance. Both
        table fingerprints and row counts matched the receipt. See the
        [West restore proof](tmp/tasks/dev/west-audit-1511-RNorhiU5/west-restore.json).
  - [x] Verify the 16:11 UTC West alert-audit backup. An independent reader verified both
        private object versions with zero writes. Both named replicas and the public endpoint
        matched the native completion. See the
        [scheduled backup and independent checks](tmp/tasks/dev/west-audit-1611-rlaGHpXT/README.md).
  - [x] Verify the 14:11 UTC West alert-audit backup. Independent readback verified both
        private versions. A proxy OOM kill interrupted the raw scrape on both replicas. All
        three routes matched the native time by 14:14:59 UTC. See the
        [West backup and exporter checks](tmp/tasks/dev/west-audit-1411-66tN4XIa/README.md).
  - [x] Verify the 13:11 UTC West alert-audit backup. The Job completed at 13:11:12 UTC. An
        independent reader verified both private object versions. The replicas first sampled
        the new success 53 seconds apart. All three routes matched at 13:12:57 UTC. See the
        [West backup and scrape comparison](tmp/tasks/dev/west-audit-1311-GdYMqqQt/README.md).
  - [x] Verify the 12:11 UTC West alert-audit backup. It completed at 12:11:08 UTC. An
        independent read verified both private object versions. Both monitoring replicas and
        the public route matched the native completion. See the
        [West backup and monitoring proof](tmp/tasks/dev/west-audit-1211-3KiBMqi4/README.md).
  - [x] Verify the 10:11 UTC West alert-audit backup. The Job completed at 10:11:41 UTC, and an
        independent reader verified both private object versions. Replica 0 recorded the
        success one evaluation later than replica 1. All three endpoints then reported the
        native time. See the
        [backup and scrape comparison](tmp/tasks/dev/west-audit-1011-Vwx9kQDc/README.md).
  - [x] Restore command-only failure archives when the application supplies its own `common`
        package. PurpleAir failed to archive diagnostics from its application directory. The
        local fix saved all four artifacts and preserved the original child environment and
        exit. GitLab job 199704 published the image. Both native fixtures passed. The bridge's
        00:02 UTC Job reconciled 62 firing alert series on the new digest. The PurpleAir
        schedule uses the same digest. Its 00:10 UTC Job completed on that digest. See the
        [rollout and scheduled checks](tmp/tasks/dev/bridge-archive-read-2356-Vu0ISg/README.md)
        and the
        [failure and package checks](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md#failure-archives).
        Both 14:00 UTC failed attempts reproduced the import error. The West reader found no
        object versions under either Pod or the owning Job. Each native log remains available.
        See the
        [fresh archive and delivery check](tmp/tasks/dev/influx-snapshot-1400-hcZhbHaK/README.md#failure-archive-recheck).
  - [x] Search West, Central, and East for the seven newly retired Splat Jobs' execution logs.
        All 21 prefix checks completed. West kept 75 object versions. Those versions and the 15
        saved event lists contained no matching Pod UID or execution log. Both replicas lacked
        namespace coverage during the original windows. See the
        [archive and monitoring scope](tmp/tasks/dev/retired-splat-0917-UNOqEA2k/README.md).
  - [x] Verify the 09:11 UTC West alert-audit backup. The scheduled Job completed at 09:12:06
        UTC. An independent reader verified both private object versions. Both named replicas
        and the public endpoint matched its completion time. See the
        [readback](tmp/tasks/dev/kafka-native-cpu-FJ0SzlrE/west-0911/west-readback.json) and
        [monitoring check](tmp/tasks/dev/kafka-native-cpu-FJ0SzlrE/west-0911/monitoring-comparison.json).
  - [x] Keep firing CPU underuse warnings active through brief scrape gaps. Two proxy OOM kills
        led to six false recoveries. The three-minute grace passed the captured replay and the
        full suite. Both replicas loaded it and kept all seven pending alert start times. See
        the
        [CPU, delivery, and rollout checks](tmp/tasks/dev/urgent-health-2056-20261126-OWH0Oo/README.md).
  - [x] Protect the CVAT TLS and CephFS free-space schedules after the 19:00 UTC deadlines.
        Both checks now exclude `prp-gpu-2.t2.ucsd.edu`. The 19:30 and 19:45 TLS Jobs passed.
        The 20:00 CephFS Job passed in 23 seconds and reported 2,068.11 GB available on the
        original West claim. The alert bridge recorded one acceptance for each failed schedule.
        Review the hold on December 2. See the
        [live placement and scheduled checks](tmp/tasks/dev/health-placement-20261126-RhuCa1/README.md).
  - [x] Verify direct ODM schedule recovery after the 20:10 UTC launcher delay. Three ticks
        skipped while the original launcher waited on Chico. The original run and the 20:50
        scheduled run both passed in Kubernetes and Dagster. The latest 20 application runs
        passed. Both Prometheus replicas recorded a separate 25-minute runtime image pull
        during the wait. See the
        [terminal and schedule checks](tmp/tasks/dev/chico-image-wait-2038-20261126-uFDTmu/README.md#direct-odm)
        and [journal verification](tmp/tasks/dev/odm-liveness-2010-20261126-jNDqrW/README.md).
  - [x] Verify bridge recovery after the 20:12 UTC Job reached its deadline on Chico. The
        initializer image waited until 20:38. The next two scheduled Jobs passed. Both replicas
        and the public endpoint matched the 20:41 Job's success. The Mac monitor recorded one
        accepted failure and one accepted recovery. See the
        [image events and SMTP audit](tmp/tasks/dev/chico-image-wait-2038-20261126-uFDTmu/README.md#alert-bridge).
  - [x] Report assigned Dagster run Pods that stay Pending past the 900-second grace period.
        GitLab job 199712 published the image. The native fixture verified assigned Pods at 899
        and 900 seconds and an unassigned Pod at 900 seconds. The 00:40 UTC health Job
        completed on the released digest. See the
        [runtime and scheduled verification](tmp/tasks/dev/operations-health-ci-replay-0026-JZqFRI/README.md).
  - [x] Verify CVAT recovery after the November 26 18:25 UTC Redis liveness restart. Two
        autoscaler Jobs failed while Redis replayed its append-only file for 92 seconds. Later
        Jobs passed. The backend and Redis each had a ready endpoint, and the public API
        returned HTTP 200. See the
        [native recovery and alert checks](tmp/tasks/dev/cvat-autoscaler-1826-20261126-o4MmlL/README.md).
  - [x] Verify the November 27 CVAT autoscaler deadline and recovery. The 06:34 UTC Pod ran its
        autoscaler for 12 seconds and exited zero. Kubernetes marked the Job failed nine
        seconds later at its five-minute deadline. Both replicas recorded the next success at
        06:39:17 UTC. Neither delivery history recorded an email for either deadline alert. The
        09:35 UTC run finished in 213 seconds after two image pulls. The public API returned
        HTTP 200. See the
        [Job, pull, and alert checks](tmp/tasks/dev/cvat-deadline-0634-7m1Y3A68/README.md).
  - [x] Verify the four CVAT autoscaler archives from the Redis restart. West kept 16 private
        object versions. Each saved traceback matches its native Pod log. The failed-run alert
        stayed pending, and both history sources had zero delivery rows. See the
        [archive and alert audit](tmp/tasks/dev/cvat-autoscaler-archive-20261126-QEaazP/README.md).
  - [/] SKIP: Match the CVAT Redis stall to the backing Ceph placement groups. Both replicas
    saw the client's queued requests stop completing. The next nine write completions added
    96.816 seconds of combined write time. Redis throttling counters stayed flat. The disk
    behind `osd.151` reached 253 in-flight requests. The storage owner needs to match the Redis
    RBD image's acting groups and check the client and OSD logs from 18:21 to 18:28 UTC. The
    project account cannot read those logs. See the
    [raw I/O and CPU comparison](tmp/tasks/dev/cvat-redis-io-window-20261126-iawGDI/README.md),
    [OSD, disk, and image comparison](tmp/tasks/dev/cvat-rbd-attribution-20261126-BmgoVk/README.md)
    and the
    [storage and probe evidence](tmp/tasks/dev/cvat-autoscaler-1826-20261126-o4MmlL/README.md#storage-and-probes).
  - [x] Recover CVAT after repeated November 28 Redis restarts. The same RBD claim mounted on a
        tested host, and Redis replayed its append-only file. Three public requests returned
        HTTP 200. Scheduled autoscalers completed after recovery. The storage owner still needs
        to trace the earlier disk stall. See the
        [recovery and CSI evidence](tmp/tasks/dev/cvat-redis-recovery-0245-20261128-WdGOtXJI/README.md).
  - [/] Restore CVAT nginx after the second November 28 Redis restart. The backend socket
    returns HTTP 200. The public route returns HTTP 503 with zero ready endpoints. The
    Fullerton check attached both original claims and reached its deadline during CSI mounts.
    Keep the original Pod until both mounts pass on a candidate host. See the
    [backend and mount evidence](tmp/tasks/dev/kafka-rook-0327-20261128-ll8LUZPJ/README.md#cvat-backend).
    Both claims also timed out on the original node and on Tide-03 after Kafka regained minimum
    ISR. See the
    [warm and replacement mount checks](tmp/tasks/dev/cvat-warm-backend-0338-20261128-bjNXHcFo/README.md#cvat).
  - [/] Restore the two Dagster runs held during the West CephFS incident. Both original Pods
    remain in ContainerCreating on separate nodes and recorded timeouts on the same claim. The
    scheduled checker detected both runs. Its failure-log upload timed out. The free-space Job
    reached its deadline, and a separate read found 2.07 TB available on the original West
    claim. See the
    [Pod and capacity checks](tmp/tasks/dev/cvat-warm-backend-0338-20261128-bjNXHcFo/README.md#dagster-and-west-capacity).
  - [x] Verify the 02:31 UTC East backup after Prometheus recovery. The Job completed at
        02:31:19 UTC. A separate reader verified both exact private versions. Both named
        replicas and the public endpoint matched the native time. See the
        [scheduled East readback](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/east-0231/README.md).
  - [x] Verify the 02:04 UTC Splat failure alerts. Both replicas and the public endpoint
        reported the same 69 Jobs. Each matched a native failure, a saved acknowledgment, and
        one SMTP acceptance. The bridge had zero pending terminal deliveries. See the
        [live alert audit](tmp/tasks/dev/priority-waits-0203-20261127-nB94p4/README.md).
  - [x] Verify the 04:31 UTC East backup and terminal alert state. The independent reader
        verified both exact private versions. Both replicas and the public endpoint matched all
        three regional completion times. They showed 67 live batch alerts and two newly retired
        Jobs. Each of the 69 UIDs kept one accepted failure email. See the
        [regional backup and terminal audit](tmp/tasks/dev/terminal-audit-0430-20261127-bs0dMW/README.md).
  - [x] Verify the 05:11 UTC West backup and the next exporter outage. The independent reader
        verified both private versions. The deployed fallback covered all 24 missing memory
        evaluations. Both replicas kept all four warning timers. All three monitoring endpoints
        then recorded the native backup completion time. See the
        [backup and outage evidence](tmp/tasks/dev/west-audit-0511-31x4Fppl/README.md).
  - [x] Verify the 05:21 UTC Central backup and terminal delivery state. An independent reader
        verified both private versions. Both replicas and the public endpoint matched the
        native completion time and agreed on 65 firing Jobs. The two newly retired UIDs kept
        their acknowledgments. Each of the 67 UIDs still has one accepted failure email. See
        the [backup and alert audit](tmp/tasks/dev/central-audit-0521-pl6yQUaQ/README.md).
  - [x] Verify the 07:21 UTC Central backup and reconcile terminal delivery records. An
        isolated restore from the two private versions matched both table fingerprints. Both
        replicas and the public endpoint matched the native completion time. The 65 previously
        audited Job UIDs kept one accepted failure email each. Five Jobs were gone. The bridge
        kept their saved acknowledgments, and the three remaining alerts had raw samples in the
        30-minute rule window. Keep the alert observer active until they clear. See the
        [backup, delivery, and retention checks](tmp/tasks/dev/urgent-waits-0721-XiyoehN5/README.md).
  - [x] Restore the 07:31 UTC East backup and check the last retired Splat alert. The exact
        backup versions restored 5,944 events and matched both table fingerprints. All three
        monitoring endpoints matched the backup time and cleared the retired alert. The 65
        failure delivery records retained one SMTP acceptance each. See the
        [restore and delivery checks](tmp/tasks/dev/urgent-kafka-0728-zCcbpPwv/README.md).
  - [x] Restore the 05:31 UTC East backup from its exact private versions. The temporary
        database matched both table fingerprints and recovered 5,944 audit events. Both
        replicas and the public endpoint recorded the native completion time. See the
        [readback and isolated restore](tmp/tasks/dev/east-audit-0531-nmIok5PB/README.md).
  - [x] Verify the November 27 01:31 UTC East alert-audit backup. The writer finished at
        01:31:44 UTC. A separate reader verified both private object versions. Both replicas
        and the public endpoint matched the native time. See the
        [scheduled East readback](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/east/README.md).
  - [x] Verify the November 27 01:11 UTC West alert-audit backup. The Job finished at 01:11:08
        UTC. A separate reader verified both private object versions. Both replicas and the
        public endpoint matched the native time. See the
        [scheduled West readback](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/west/README.md).
  - [x] Verify the November 27 00:31 UTC East alert-audit backup. The writer finished at
        00:31:20 UTC. A separate reader verified both private object versions. Both Prometheus
        replicas and the public endpoint matched the native completion time. See the
        [East backup checks](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/east/README.md).
  - [x] Verify the November 27 00:21 UTC Central alert-audit backup. The writer finished at
        00:21:21 UTC. A separate reader verified both private object versions. Both Prometheus
        replicas and the public endpoint matched the native completion time. See the
        [Central backup checks](tmp/tasks/dev/gitlab-write-probe-20261127-rFONOw/central/README.md).
  - [x] Verify the November 27 00:11 UTC West alert-audit backup. The writer finished at
        00:12:23 UTC. A separate reader verified both private object versions. Both Prometheus
        replicas and the public endpoint matched the native completion time. See the
        [writer and readback checks](tmp/tasks/dev/priority-waits-0010-20261127-lii3Ih/west/README.md).
  - [x] Verify the November 26 23:31 UTC East alert-audit backup. The writer finished in 57
        seconds. A separate reader verified both private object versions. Both replicas and the
        public endpoint matched the native completion time by 23:33:43 UTC. See the
        [East backup and CronJob ownership audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md).
  - [x] Verify the November 26 23:21 UTC Central alert-audit backup. The writer finished in 20
        seconds. A separate reader verified both private object versions. Both replicas and the
        public endpoint matched the native completion time at 23:22:51 UTC. See the
        [Central backup and alert checks](tmp/tasks/dev/central-audit-2321-20261126-NNVEWj/README.md).
  - [x] Verify the November 26 23:11 UTC West alert-audit backup. The writer finished in 17
        seconds. An independent reader verified both private object versions. Both replicas and
        the public endpoint matched the native time by 23:13:25 UTC. See the
        [scheduled backup and monitoring comparison](tmp/tasks/dev/west-audit-2311-20261126-FvXV3L/README.md).
  - [x] Verify the November 26 22:11 UTC West and 22:31 UTC East alert-audit backups. Both
        scheduled writers passed. Separate readers verified both exact private object versions
        for each backup. Both replicas and the public endpoint matched the native times for
        West, Central, and East. See the
        [regional backup audit](tmp/tasks/dev/regional-audit-2302-20261126-xomKLj/README.md).
  - [x] Verify the November 26 21:31 UTC East alert-audit backup. The scheduled Job completed
        in 21 seconds. Both private object versions passed independent readback. Both replicas
        and the public endpoint matched the native time. See the
        [writer and readback evidence](tmp/tasks/dev/east-audit-2131-20261126-Yfj9pD/README.md).
  - [x] Verify the November 26 21:21 UTC Central alert-audit backup. The scheduled Job finished
        in 50 seconds. Both private object versions passed independent readback. Both replicas
        and the public endpoint matched the native completion by 21:23:05 UTC. See the
        [scheduled writer and storage checks](tmp/tasks/dev/central-2121-20261126-lDOn6y/README.md).
  - [x] Verify the November 26 21:11 UTC West alert-audit backup. The scheduled Job completed
        in 62 seconds, including a 46-second image pull. Both private object versions passed
        independent readback. Both replicas and the public endpoint matched the native time.
        See the
        [writer, storage, and monitoring checks](tmp/tasks/dev/west-audit-2111-20261126-8X1vss/README.md).
  - [x] Verify the November 26 20:31 UTC East alert-audit backup. The scheduled Job completed
        in 26 seconds. Independent readback verified both private object versions. Both
        Prometheus replicas and the public endpoint matched the native completion time. See the
        [scheduled Job, readback, and metrics](tmp/tasks/dev/east-audit-2031-20261126-RSZN4j/README.md).
  - [x] Restore the November 26 18:21 UTC Central and 18:31 UTC East alert-audit backups. Both
        archived snapshots restored in separate temporary databases. Each table's row count and
        fingerprint matched its receipt. Both replicas and the public endpoint report the exact
        completion times. See the
        [exact-version restore and alert checks](tmp/tasks/dev/east-audit-restore-1831-20261126-0qgtGN/README.md).
  - [x] Verify the November 26 17:11 UTC West and 17:31 UTC East alert-audit backups. Exact
        readback passed for both private archive and receipt pairs. Both Prometheus replicas
        and the public endpoint report both completion times and Central's prior success.
        Central remained below the stale alert threshold. See the
        [regional backup and alert checks](tmp/tasks/dev/regional-audit-1737-20261126-G8OyK3/README.md).
  - [x] Verify the November 26 16:31 UTC East alert-audit backup. The writer completed in 23
        seconds. An independent reader verified both private object versions and the encrypted
        archive hash. The receipt contains both table fingerprints. Both Prometheus replicas
        and the public endpoint report the exact native completion time. See the
        [scheduled backup evidence](tmp/tasks/dev/east-audit-1631-20261126-Re5zu2/README.md).
  - [/] Qualify CPU-only verification for unchanged nightly reference ingestion. The original
    GPU Job completed at 12:13:09 UTC and reused all 777 PDFs. Separate CPU checks matched all
    source objects, the checkpoint, and both Qdrant indexes. MCP commit `a29edfa` adds the
    suspended CPU-first schedule and preserves one GPU writer for changed inputs. The candidate
    passed server dry run. The CPU image context matches the CI plan. The protected MCP branch
    has no runner with the required tag. The project account cannot create the admission policy
    binding for the restricted launcher. Keep the GPU schedule active. See the
    [native checks](tmp/tasks/dev/reference-gpu-admission-1202-Lf5RGmXI/README.md) and
    [build and access checks](tmp/tasks/dev/reference-cpu-ci-0044-CYqbZf/README.md).
  - [x] Verify the November 26 nightly reference-ingest run. The 12:00 UTC Job finished in 117
        seconds, verified 777 documents and reported zero errors. Both Prometheus replicas
        recorded its exact success time. See the
        [native run and alert checks](tmp/tasks/dev/reference-terminal-1202-20261126-15sHUA/README.md).
  - [x] Audit terminal Job alerts at 09:34 UTC. Both replicas and the public endpoint agreed on
        83 native failures. All 26 retired Jobs were absent. The newly firing B-North mapping
        Job failed on the NumPy import. Its UID had one SMTP acceptance and a verified private
        capture. See the
        [terminal Job audit](tmp/tasks/dev/terminal-alert-audit-0934-20261126-GuqGhN/README.md).
  - [x] Audit terminal Job alerts at 19:45 UTC. Both replicas and the public endpoint agreed on
        73 native failed Jobs. Each UID had one bridge acknowledgment and one SMTP acceptance.
        Ten Jobs from the earlier firing set were absent. See the
        [native and delivery comparison](tmp/tasks/dev/terminal-job-recheck-1945-20261126-LVt3zh/README.md).
  - [x] Verify retained records for seven retired Splat Jobs. West has 22 private captures for
        the seven UIDs. Each UID has one SMTP acceptance. Four Jobs have execution logs. See
        the
        [archive and delivery check](tmp/tasks/dev/retired-splat-2003-20261126-YSEAzd/README.md).
  - [x] Verify recovery of the B-North Splat sky-color replay. The second Job drops the NumPy
        import and completes on the same image. It checks the original expected PLY digest and
        compares the saved output byte for byte. Preserve the first Job's audit evidence. See
        the [retry comparison](tmp/tasks/dev/urgent-reference-1158-20261126-lKA6To/README.md).
  - [x] Reconcile existing archive receipts before retrying a lost capture. The live bridge
        image recovered all three B-North capture receipts for the exact Job UID. The check
        used no writes and started no capture. The delivery audit still has one SMTP acceptance
        for that UID. See the
        [native readback and delivery audit](tmp/tasks/dev/bridge-capture-reuse-live-0031-GZqFXF/README.md).
  - [x] Verify bridge schedule recovery after the 09:33 UTC Job reached its deadline. Both
        images were cached on Haosu-09. The worker reconciled 89 alerts and exited zero at
        09:37:41. Kubernetes recorded terminal failure at 09:39:26. The 09:41 UTC Job completed
        on the pinned image in 25 seconds and reconciled 85 alerts. See the
        [startup and cleanup timeline](tmp/tasks/dev/terminal-alert-audit-0934-20261126-GuqGhN/README.md#bridge-schedule).
  - [x] Keep Chase CI-07 off the alert bridge and both ChirpStack archive watchdogs. The 11:55
        UTC failures included a missing NVIDIA runtime binary. Kubernetes marked the 12:05
        bridge Pod for eviction after startup. Each 12:59 scheduled Job passed on another node.
        Preserve the separate overdue Dagster review. See the
        [failure events and scheduled readback](tmp/tasks/dev/bridge-1155-1205-20261126-WLc2d0/README.md).
  - [x] Keep the CPU pressure warning active through brief telemetry gaps. Two false recoveries
        matched gaps on both replicas while raw use stayed above the threshold. Both replicas
        loaded the three-minute recovery grace and preserved the pending alert's start time.
        The captured trace passed replay. See the
        [CPU audit and reload check](tmp/tasks/dev/urgent-alert-recheck-1313-20261126-YWDNBk/README.md#cpu-pressure-warning).
  - [x] Qualify UID-based terminal diagnostic capture reuse. The published image reuses the
        same capture through a missed poll or changed activation time. A replacement UID starts
        a new capture. The 08:45 UTC scheduled Job completed on the verified digest. See the
        [capture identity check](tmp/tasks/dev/terminal-capture-identity-20261125-2L4wyk/README.md)
        and
        [published-image checks](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/README.md).
  - [x] Verify both Prometheus replica reads after the outage. The replacement replica finished
        replay at 06:36 UTC. Both named queries passed. The 06:37 bridge Job reconciled 115
        firing alerts and the stored outage state cleared. Both replicas agreed on 106 terminal
        Job alerts at 06:38 UTC. Preserve the Pod and Service evidence for the monitoring
        owner. See the
        [outage and recovery evidence](tmp/tasks/dev/prometheus-replica0-dns-20261125-b5f8PE/README.md).
  - [x] Preserve terminal Job delivery during a replica outage. The exact CI image kept pending
        delivery after a simulated rejection and accepted it once on retry. Full replica reads
        still govern generic alerts and recovery. The live CronJob installs the same digest and
        reconciled 85 firing alert series at 08:45 UTC. See the
        [published-image and scheduled checks](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/README.md).
  - [x] Recheck bridge startup on `ry-gpu-08.sdsc.optiputer.net`. The 07:48 UTC Pod failed
        before Python started. Two credential-free checks then started Python on the same host.
        The second check imported the bridge module and passed on both test nodes. Retain the
        separate Splat GPU hold. See the
        [native startup checks](tmp/tasks/dev/bridge-gpu08-0802-20261126-KqG3Zk/README.md).

- [x] Complete the Mac Studio nightly upload retry after a West S3 read timeout. The standard
      LaunchAgent started the retry at 11:08 UTC and finished at 11:44 UTC. The uploader exited
      and a signed West listing confirmed its ticket was absent. Both Prometheus replicas
      cleared the freshness and Job failure alerts. The 11:48 UTC archive dead-man Job passed.
      See the
      [timeout and retry evidence](tmp/tasks/dev/wait-skip-1103-20261126-06EMXk/README.md).

- [x] Complete the November 27 Mac Studio nightly upload retry after a West S3 listing timeout.
      The exact page passed on a fresh read. The standard LaunchAgent started after bisync
      released the local lock. The upload finished at 11:00:23 UTC, and a signed West listing
      confirmed its ticket was gone. The 11:01 UTC scheduled dead-man passed. See the
      [recovery and terminal checks](tmp/tasks/dev/studio-nightly-1038-x3JyCA6f/README.md).

- [x] Qualify the Dagster image from GitLab job 199093. Its digest passed two native import
      checks and GitLab job 199317 recorded a successful reuse receipt. Job 199345 published
      the newer merged inputs. Its native import check passed in 26 seconds, and its digest
      matches the exact GitLab receipt. See the
      [CI reuse verification](tmp/tasks/dev/dagster-ci-reuse-20261125-yzt1Gt/README.md) and the
      [newer publication and native check](tmp/tasks/dev/direct-odm-live-0813-20261126-tz7hdy/README.md#dagster-ci-receipt).

- [x] Verify the September 25 combined mission hold. The four published orthomosaics use all
      five approved captures. The approval remains terminal, the launcher is suspended, and
      Dagster has no active run for the batch. Keep the approval and reopen this task if a
      combined product is requested. See the
      [live hold check](tmp/tasks/dev/sept25-hold-recheck-2046-rPob3n/README.md).

<!-- working-on: Create and verify daily East and Pacific mirrors of West ihv-data. -->

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Preserve the daily
  West refresh and its writers. Reuse the existing Pacific claim and paths in place. Keep
  replaced destination files and disable destination deletions. The complete East inventory
  checked 993,680 paths and passed the 256 GiB reserve check. The first seed failed. The
  November 24 retry passed both inventories and began copying 995,380 files. Kubernetes marked
  its node NotReady before the Pod entered deletion. The sampled OOM counter stayed at zero. A
  third seed finished the initial transfer and checked 569,962 of 997,122 source files by 08:10
  UTC. The Eviction API removed its Pod before a node reboot at 08:33 UTC. The Job failed and
  left no receipt. A separate East-only check found the required directories, three retained
  version directories, 1.87 TiB free and no exclusive writer lock. Reuse the existing files for
  the next attempt after GitLab job 199336 supplies the verified image. Keep both schedules
  suspended. Require independent full readback before activation. Pacific still needs a working
  mount. See the
  [eviction and East control check](tmp/tasks/dev/east-seed-evicted-0834-20261126-uGpcJQ/README.md),
  [source checksum progress and mount space](tmp/tasks/dev/urgent-checksum-20261125-KdqUKq/east-hash-and-space-2202.json),
  [handoff check](tmp/tasks/dev/urgent-checksum-20261125-KdqUKq/README.md#east-media), the
  [reader preflight](tmp/tasks/dev/urgent-release-20261124-aYGkmH/README.md#east-media) and the
  [node retry](tmp/tasks/dev/urgent-20261124-jIn6Jf/README.md#east-media-seed) and
  [seed and mount evidence](tmp/tasks/k8s/health-recovery-20261124-VuUXMx/README.md#shared-media).
  - GitLab job 199336 published the verified mirror image. A new seed now runs on the original
    claims. The initial copy finished, and the writer published two West and three East
    checksum assignments for 998,928 files at 10:08 UTC. All five readers now report Ready. The
    fifth became Ready at 10:53 UTC on its original Pod and the pinned image. Its pull event
    records 4.962 seconds and nearly two hours including waiting. Both Prometheus replicas
    recorded a failed runtime pull of more than three hours on the same node. The writer still
    has no shard reports. An observer checks the exact Job UIDs and starts the East-only reader
    after complete receipts. See the
    [reader startup and pull timing](tmp/tasks/dev/east-reader-start-1053-20261126-8acigQ/README.md)
    and the
    [coordinated seed launch](tmp/tasks/dev/bridge-release-smoke-0839-20261126-WHnUJz/east-seed.md).
  - All four running readers gained CPU time between the 10:35 and 10:36 UTC samples. Each
    waited on CephFS metadata in the first sample. Hashing and shard reports were still
    pending. Both Prometheus replicas saw two other running Pods with later container starts on
    the fifth reader's node while it waited. See the
    [reader stage and node checks](tmp/tasks/dev/east-reader-stage-1035-20261126-enCs4R/README.md).
  - Both West readers started SHA-256 hashing on their original Pods. At 11:53 UTC their local
    files contained 6,286 and 1,344 checksum rows. All three East readers still checked file
    metadata. The writer's relay had no shard reports. See the
    [hashing and relay checks](tmp/tasks/dev/east-shard-followup-1152-20261126-H4CY5b/README.md).
  - All five original readers were hashing by 13:54 UTC. The writer remains active and still
    needs all five reports. Both schedules remain suspended. See the
    [reader and writer checks](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#east-mirror).
  - At 15:26 UTC the writer had the first West checksum report. The four remaining readers
    increased checksum output. Keep the original Jobs running through the full writer receipt
    and the separate East readback. See the
    [writer relay and reader comparison](tmp/tasks/dev/central-lag-east-1524-20261126-E8VDTp/README.md#east-mirror).
    At 16:36 UTC all four readers had added checksums over a 47-minute sample. Both indexed
    Jobs and the writer kept their original UIDs. See the
    [reader progress and runtime check](tmp/tasks/dev/east-mirror-progress-1635-20261126-rsX700/README.md).
  - All five checksum reports were present by 01:33 UTC. The last East report matched all
    295,905 assigned paths. The original writer opened the five reports and gained CPU time
    between samples. Wait for its full receipt and independent readback. The original observer
    and its admission supervisor remain live. Keep both schedule holds. See the
    [proof merge](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/east-seed-progress.md)
    and
    [admission and handoff checks](tmp/tasks/dev/east-readback-admission-2226-20261126-VUUcI5/README.md).
  - The scheduled West refresh completed at 03:38 UTC. The original East writer still advanced
    its proof at 03:50 UTC. All five readers still waited for another assignment or the finish
    marker. Each peaked below 1 millicore and 48 MiB of working memory. See the
    [West completion and East reservation checks](tmp/tasks/dev/priority-waits-0158-20261127-TA2nSr/west-refresh-and-east-reservations.md).
  - [/] Shorten the East writer's destination metadata checks during proof merge. The local
    writer overlaps up to eight checks and preserves proof order and atomic output. Both
    reviews and the full gate passed. A Linux fixture produced identical output for 2,048 paths
    with a modeled metadata delay. GitLab job 199708 published the change. Measure proof merge
    on a full native run and qualify its independent readback. See the
    [writer wait and validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md).
  - [/] Test releasing reader reservations after each checksum report. The operator tool starts
    indexed Jobs for a published round after earlier Jobs complete. It binds the relay to the
    exact writer UID and limits reader time to the writer's remaining budget. Both reviews and
    the full gate passed. The current admission check passed after the scratch fixture used
    separate node selector terms. A fresh reader verified all 500,000 proof rows on a second
    node. GitLab job 199708 published the one-round worker. Native indexed Jobs on two scratch
    claims released four reader Pods before round two started. The new readers verified the
    retained proofs and the independent readback checked all eight files. See the
    [indexed reader and readback check](tmp/tasks/dev/mirror-indexed-0143-xwXVym/README.md) and
    the
    [current fixture and admission checks](tmp/tasks/dev/continued-waits-1643-igcjLfYc/README.md).
    At 02:40 UTC, the five original readers requested 10 CPU cores, 10 GiB of memory, and 10
    GiB of ephemeral storage after publishing their first reports. Each peaked below 1
    millicore and 48 MiB in the prior 30 minutes. Keep those readers available for later
    assignments until the writer closes. The maintained launcher created both indexed readers
    for a native scheduled writer on disposable claims. The writer and a separate readback
    verified all eight files. Qualify the launcher and full readback on the production data.
    See the
    [scheduled launcher and readback test](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md),
    [live reservation and merge checks](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md),
    [launcher and native admission checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/README.md)
    and
    [one-round reader validation](tmp/tasks/dev/priority-waits-0050-20261127-98zJh7/README.md).
  - [x] Replace the five active seed readers with one-CPU, 2 GiB readers. Kubernetes removed
        the five original Pods by 07:44 UTC and admitted both replacement Jobs at 07:51 UTC.
        All five new Pods reached Ready with one effective CPU and a 2 GiB memory limit. The
        writer kept its UID and the five saved reports. The original reviewer and
        destination-only readback both passed server dry run. Continue monitoring the writer
        and the independent readback. See the
        [cutover and runtime checks](tmp/tasks/dev/east-reader-cutover-cFSJazST/README.md).
  - [x] Restart the East seed writer with one CPU and 2 GiB requested. NRP listed only the
        writer. Kubernetes stopped the old writer and its five readers. All six replacements
        reached Ready on the original claims. The portal cleared, and a new Job passed server
        dry run. The writer started a new verification session. Follow the full receipt and
        independent readback before activating either schedule. See the
        [cutover and monitoring checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md).
  - At 10:01 UTC the writer was still active. Its last progress log reported 380,000
    destination files. Two samples found the same East directory open while the process waited
    for CephFS metadata. Both replicas reported no matching East Ceph health warning. The
    project account cannot read the East metadata service logs. See the
    [inventory wait checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md#east-inventory-wait).
  - At 13:11 UTC the three East readers were still in Ceph metadata checks. Both West readers
    started checksums and their read counters increased. The relay had no completed reports.
    The running image lacks bounded metadata reads. Both replicas showed East metadata lookup
    completions. The project account cannot read the metadata server logs. See the
    [live reader and metadata checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md#checksum-reader-progress).
  - [x] Verify all five seed readers began checksums. The last East reader cleared its metadata
        wait on the same Pod. At 14:46 UTC, all five readers had written checksum output and
        the original writer was active. The writer's receipt and independent readback remain
        pending. See the
        [reader and writer checks](tmp/tasks/dev/east-writer-rightsize-Yv45qLyw/README.md#1446-utc-checksum-progress).
  - [x] Verify the first checksum report from the current East seed. The writer's relay
        received the West slot 1 report at 16:49:51 UTC. Its header matches the current
        session, claim, and plan digest. The other four readers added checksum output without a
        Pod replacement. The full receipt and independent readback remain pending. See the
        [relay and reader checks](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/east-seed.md).
  - [x] Measure bounded concurrency for the East destination inventory. The local prototype
        matched 5,761 files and rejected three special-file controls. The read-only East Job
        matched 167 files across eight cohorts. Four workers cut the first-pass median from
        1.34 seconds to 0.38 seconds. See the
        [inventory benchmark](tmp/tasks/dev/east-destination-scan-uKKV60hy/README.md).
  - [/] Apply bounded directory reads to the East destination inventory. Preserve path checks,
    writer ownership, and the full validation pass before transfer. The generated East writer
    uses four workers. GitLab job 199708 published the change. A native fixture on that digest
    verified the copy and destination readback. Qualify the full dataset and its independent
    readback before changing the live schedule. See the
    [implementation and validation](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md).
  - [/] Reduce retained memory in the destination-only readback. The worker releases the parsed
    receipt before rclone and reloads the path set from a verified checksum manifest. A Linux
    fixture verified all 998,928 files. Container peak fell from 2,048 to 1,651 MiB with zero
    memory limit events. Both reviews and the full gate passed. GitLab job 199708 published the
    change. Qualify the full scheduled readback at its existing limit. See the
    [readback measurements](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md) and
    the
    [parser peak comparison](tmp/tasks/dev/east-readback-decode-2356-20261126-IVkf7l/README.md).
  - The pending East readback now requests one CPU, 4 GiB of memory, and 2 GiB of scratch. The
    observer and admission supervisor track the original seed and indexed Jobs. See the
    [readback budget and admission](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
  - Pacific's read-only inventory checked 1,000,768 paths and cleared the reserve check. Its
    writer now runs on the original claims at one CPU and 2 GiB requested. The checksum and
    destination readback handoffs are active. GitLab job 199708 published the reviewed mirror
    worker. See the
    [writer and publication checks](tmp/tasks/dev/bridge-archive-read-2356-Vu0ISg/README.md).
  - [/] Reduce the East reader metadata scan time with bounded concurrent file checks. Preserve
    both fingerprint checks and sorted checksum proofs. The full gate and a Linux fixture
    passed. GitLab job 199708 published the change. Measure a full East run with independent
    readback. The active seed continues on its pinned image. See the
    [metadata samples and verification](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md).
  - The November 25 West refresh replaced four sampled files in the active East selection after
    its checksum pass began. The active worker requires an unchanged source inventory. The
    scratch snapshot check returned permission denied, and the namespace cannot create
    VolumeSnapshots. Qualify an immutable source view or reconcile changed paths before another
    seed. Keep the West refresh running. See the
    [source change and snapshot checks](tmp/tasks/dev/east-source-cohort-20261125-24Rsfp/README.md).
  - GitLab job 199336 published the worker that retains unchanged checksums and verifies
    changed paths in up to three passes. The running writer's source hash matches that release.
    Native CephFS copy and readback checks passed before release. Verify the current seed
    receipt and independent readback before activation. See the
    [reconciliation checks](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md)
    and the
    [live image check](tmp/tasks/dev/east-mirror-progress-1635-20261126-rsX700/README.md).
  - The third East seed reached 347,763 source checksums at the throughput check. Its observed
    rate puts one full source read at 21.8 hours. The East-node sample matched all six files on
    both claims. The West-node control timed out on East. The 20-hour daily limit remains
    unqualified. See the
    [throughput checks](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/README.md).
  - Two East read-only tests matched all 192 files. The hash rate with 32 workers rose by 28%
    to 31% over eight workers. Peak throughput was 50.4 MB/s. The daily job needs about 124
    MB/s for one read pass. Keep the schedules suspended. See the
    [checksum worker comparison](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/README.md).
  - Parallel East readers matched 128 files at 76.3 MB/s on two nodes and 192 files at 141.5
    MB/s on three nodes. The fourth node missed the start while pulling the image. Measure
    sustained read rates on both claims before changing the daily job. See the
    [parallel read checks](tmp/tasks/dev/east-four-node-check-20261125-613dNz/README.md).
  - Two West and three East readers verified the same 396 files in one start window. Rates were
    177.3 MB/s on West and 132.0 MB/s on East. The sample exceeded the one-pass floor on both
    claims. Qualify sustained throughput and exact result reconciliation before changing the
    daily job. See the
    [paired claim check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md).
  - A disposable CephFS fixture verified the cross-node receipt handoff. Both readers mounted
    the data read-only, observed the writer lock, and rejected stale plans and duplicate
    receipts. Next qualify exact receipt merging and source changes under the writer lock. See
    the [handoff check](tmp/tasks/dev/mirror-proof-transport-20261125-dsvvL7/README.md).
  - A native prototype merged read-only West and East receipts under the writer lock. It
    identified exact repairs and paths for recheck after source changes. A separate Linux test
    merged 997,122 paths in 45.4 seconds under a 2 GiB limit. Integrate the reducer with the
    scheduled worker. See the
    [merge checks](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/README.md).
  - The mirror worker now uses the receipt merger when parallel verification is requested. The
    full gate, native CephFS tests, independent readback and no-push image check passed. Verify
    the immutable image from
    [GitLab job 199336](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/jobs/199336). Qualify
    sustained throughput and relay storage before a complete production run. See the
    [worker checks](tmp/tasks/dev/mirror-relay-integration-20261125-hKdHbU/README.md).
  - The native verifier processed 997,122 synthetic paths with the exact committed modules. The
    2 GiB run came within 96 KiB of its limit. The 4 GiB run peaked at 3.01 GiB and reported
    zero memory limit events. Both runs finished in about 99 seconds. Three scheduled Jobs ran
    one writer and five readers on disposable claims. The writer retained the replaced data,
    and an East-only Job verified the exact receipt. Use 4 GiB and the tested scheduling
    pattern for the next production qualification. See the
    [native scale and schedule checks](tmp/tasks/dev/mirror-relay-native-scale-20261125-coRPr6/README.md).
  - The maintained renderer creates the suspended writer and indexed reader CronJobs from a
    matching GitLab CI receipt and bound claims. Two native scheduled slots completed with the
    first Pods retained. The independent reader verified both receipts. The renderer rejected
    the older CI image. Publish the current image and qualify the full-data copy and readback.
    See the
    [maintained schedule checks](tmp/tasks/dev/mirror-scheduled-plan-20261125-tvJmBS/README.md).

- [x] Diagnose recurring East coordinated CVAT backup deadline failures and verify scheduled
      recovery. Parallel version pinning reduced capture time. The previous scheduled run
      reached its deadline after a 15-minute image pull. On November 25 the scheduled Job
      started its container in 24 seconds and finished in 485 seconds. A separate East reader
      verified the exact receipts, encrypted bundle and 337 private object versions with zero
      writes. See the
      [scheduled recovery evidence](tmp/tasks/dev/urgent-backup-readback-0657-20261125-tmH7qa/README.md#east-cvat)
      and the
      [previous catch-up](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#east-cvat).

- [x] Restore Central hourly alert-audit backup completion after a sandbox timeout. The 10:21
      Pacific Job reached its deadline during cleanup on `oru.gp-argo.greatplains.net`. After
      the exclusion, the 11:21 Job completed in 28 seconds on `moff.sdstate.edu`. An
      independent reader verified both private object versions and the full archive. Kubernetes
      and Prometheus recorded the same success time. Keep the exclusion and the December 2
      review date. See the
      [scheduled backup and readback](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#central-audit-backup-placement).

- [x] Restore the alert-audit backup image publication. GitLab retry 199709 published the
      verified backup digest with the updated Expat pin and Central redirect diagnostics. The
      00:21 UTC Central Job completed on the new image. The reader verified both private object
      versions and restored both PostgreSQL tables. Both fingerprints and all three monitoring
      routes matched. See the
      [Central release and restore](tmp/tasks/dev/central-audit-candidate-0014-xXsBPm/README.md),
      the [archive runtime rollout](tmp/tasks/dev/bridge-archive-read-2356-Vu0ISg/README.md),
      and the [published mirror fixture](tmp/tasks/dev/mirror-ci-replay-2357-hKscvf/README.md).

- [x] Restore account admission for native verification Jobs. The exact Central reader passed
      server dry run. Its native Job verified both private versions from the 16:21 UTC backup.
      The East media reader passed dry run, and the Dagster runtime passed its native smoke
      test. See the
      [admission and native checks](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/README.md)
      and the [resource history](k8s/monitoring/incidents/2026-11-26-nrp-job-admission.md).

- [x] Restore account admission after the recurring low-utilization denial. The original
      100-millicore Job passed server dry run again after the rollout. The five East seed
      readers are Ready at one CPU and 2 GiB. Both InfluxDB Pods now request 2 GiB and passed
      direct reads from their original claims. Anonymous reads recovered after standby WAL
      replay. Primary replication reports zero pending bytes. Kafka brokers 0 and 1 are Ready
      with one CPU requested and a two-CPU limit. All 645 partitions have three in-sync
      replicas. The portal now lists only the East writer, which continues to merge the five
      reports. See the
      [rollout and admission checks](tmp/tasks/dev/nrp-policy-recheck-PQ3IBD6g/README.md).

- [x] Check NRP admission and resize the idle ThingsBoard East expired-WAL drill. The signed-in
      page listed zero violations. The 100-millicore Job passed server dry run. The six East
      seed Pods already request one CPU and 2 GiB. The drill restarted with 500 millicores and
      4 GiB requested. Both claims kept their UIDs. The Ready replacement resumed read-only WAL
      streaming. See the
      [portal, sizing, and restart checks](tmp/tasks/dev/nrp-live-policy-1544-jlPvC0vz/README.md).

- [x] Reduce the East and West alert-audit database requests from 4 GiB to 2 GiB per Pod. Both
      replacements are Ready on their original claims. East replay reached the West WAL target.
      Both receiver replicas reported readiness. NRP listed zero violations and accepted the
      test Job in server dry run. The six East seed Pods kept their identities and requests.
      See the [sizing and restart checks](tmp/tasks/dev/nrp-util-live-BQDYjXFK/README.md).

- [x] Measure and lower the direct ODM Dagster run worker requests. GitLab retry 199707
      published the verified digest. The launcher, daemon, and webserver use it. The 00:20 UTC
      worker completed at 00:22:34 UTC with requests of one CPU and 4 GiB. The standalone ODM
      control kept four CPUs and 16 GiB. See the
      [rollout and scheduled worker checks](tmp/tasks/dev/dagster-resize-deploy-0009-jKuVAm/README.md).

- [x] Verify ThingsBoard during the phased Kafka rollout. The native validator passed from
      `nautilus` with three Ready brokers and two updated brokers. It verified static settings
      on all three brokers and durability for 470 topics. The gateway health check used a Ready
      replica. Topic planning and mutations still require an approved operator context and
      three updated brokers. See the
      [native verification](tmp/tasks/dev/kafka-read-only-hBW6G8Zv/README.md).

- [x] Reconcile the maintained Kafka CPU budget with the live requests. All three Ready brokers
      request 1,330 millicores and use a 1,596-millicore limit. Each kept its original claim.
      All 645 partitions have three in-sync replicas, and the native validator verified all 470
      topics. See the
      [controlled rollout and native checks](tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md#final-broker).
  - The first isolated Ceph fixture acknowledged 41,999 of 42,000 seed records. The count gate
    stopped the test and cleanup removed all three claims. The second fixture acknowledged
    41,574 of 42,000 records. The third acknowledged 5,992 of the first 6,000. Both stopped
    before the CPU comparison and removed their claims. The fourth fixture verified all 42,000
    seed records and acknowledged 2,000 more with two brokers. The restored two-CPU broker was
    still loading logs at the six-minute test limit. Cleanup removed its claims. The fifth
    fixture allows 16 minutes for log recovery with the original Kubernetes probes and checks
    that both tests reuse the same node and claim. See the
    [second fixture](tmp/tasks/dev/kafka-native-cpu-akru2OQA/README.md), the
    [third fixture](tmp/tasks/dev/kafka-native-cpu-ht21pQeR/progress.json) and the
    [fourth fixture and current test](tmp/tasks/dev/kafka-native-cpu-MTbMGUKq/README.md).
  - The fifth fixture's two-CPU control reached Ready in 311 seconds. All 645 partitions
    regained three in-sync replicas. The probes and 54,000-record offset check passed.
    Admission denied the template change with two replicas and a disruption budget of two. An
    accepted update restored the third replica and set its CPU limit to 1.2 at once. The
    candidate mounted the control's claim on the same node. See the
    [control and resumed candidate](tmp/tasks/dev/kafka-native-cpu-MTbMGUKq/README.md#fifth-fixture).
  - [x] Verify the 1.2-CPU candidate on the retained fixture volume. The broker reached Ready
        in 179 seconds. All 645 partitions regained three in-sync replicas, the three probes
        passed, and offsets matched 66,000 records. Cleanup removed all fixture claims. Live
        broker 2 reached 1.40 CPU in the sampled window. Keep the shared template open for a
        production load budget. See the
        [qualified fixture and live load](tmp/tasks/dev/kafka-native-cpu-MTbMGUKq/README.md#candidate-result).
  - [x] Verify the 1,330-millicore request and 1,596-millicore limit on retained Ceph storage.
        The broker reached Ready in 327 seconds. All 645 partitions regained three in-sync
        replicas. Three probes passed and offsets matched 54,000 records. Cleanup removed all
        fixture resources. See the
        [Kafka recovery and production checks](tmp/tasks/dev/kafka-budget-1326-V2UNpt5W/README.md#retained-volume-result).
  - [x] Apply the qualified CPU values to the maintained and live Kafka templates. The
        validator checked each broker against its owned revision. All 38 focused tests passed.
        The live read-only check verified 470 topics. The guarded OnDelete update passed its
        dry run and live readback. See the
        [Kafka template and controlled rollout](tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md).
  - [x] Restart the three Kafka brokers one at a time. Broker 0 started after the 16:10
        collector wrote to both sinks. All partitions kept a leader and two in-sync replicas in
        the startup sample. The replacement passed the claim and quota checks. See the
        [rollout and durability checks](tmp/tasks/dev/kafka-rollout-1352-gRg0Ea5p/README.md#final-broker).

- [/] Trace the Central S3 redirects that interrupted the 12:21 Pacific alert-audit backup.
  Three conditional PUT attempts returned HTTP 302. The reader found no versions from that run.
  Both prior writer nodes passed a private synthetic upload. Across 24 version checks, four
  same-URL HTTP 302 responses arrived without S3 request IDs. The 13:21 Pacific backup
  completed on the node that failed at 12:21. An independent Job verified the private archive
  and receipt by exact version. The 14:21 Pacific Job passed on Sphinx after a 115-second image
  pull. Its independent reader verified both exact versions. The 15:21 Pacific writer and
  independent reader passed on separate nodes. The 16:21 Pacific writer and independent reader
  also passed on separate nodes. The reader verified both private versions and the archive
  hash. The 17:21 Pacific writer and its independent reader also passed on separate nodes. Both
  named Prometheus replicas reported the same Kubernetes success time. The 18:21 and 19:21
  Pacific writers and their independent readers passed on separate nodes. The 20:21 backup is
  the eighth consecutive pass with exact-version readback. Both replicas recorded its exact
  success time. The ninth writer also passed. Its first reader reached its deadline during
  image pull. A reader on the prior successful node verified both private versions and the
  archive hash. Both replicas recorded the ninth writer's exact success time. The tenth writer
  and independent reader also passed. The 07:21 and 08:21 UTC writers and their separate
  exact-version readers passed. Both replicas recorded the 08:21 writer's exact success time.
  The 09:21 and 10:21 UTC writers finished in 28 and 20 seconds. Both replicas recorded their
  exact success times. The 11:21 writer finished in 26 seconds. Both replicas recorded 11:21:26
  UTC by 11:23:28. NRP denied the three reader Jobs at admission. Separate local reads verified
  both exact private versions and the archive hash for each run. The 13:21 UTC writer finished
  in 19 seconds. A separate local reader verified both exact private versions. Both replicas
  and the public endpoint recorded the new success time. The 14:21 UTC writer finished in 25
  seconds. A separate local reader verified both private versions and the archive hash. Both
  replicas and the public endpoint recorded the exact success time. The 15:21 UTC writer
  finished in 20 seconds. A separate local reader verified both private versions. Both replicas
  and the public endpoint then reported 15:21:20 UTC. Replica 0 recorded it one rule evaluation
  later than replica 1. The scrape timing accounts for that difference. The 16:21 UTC backup
  also finished in 20 seconds. The independent local reader verified both exact private
  versions and the archive hash. Both replicas and the public endpoint report the same
  completion time. The 17:21 UTC writer verified its ciphertext, then exhausted the retry limit
  after an HTTP 302 on the completion receipt upload. The minute-scoped read found one private
  encrypted archive version and zero receipt versions. Preserve the archive and verify the next
  scheduled run. See the
  [17:21 receipt failure](tmp/tasks/dev/priority-waits-1715-20261126-KXK2zL/central-failure/README.md).
  Two local restores matched both table fingerprints for the exact private archive version. The
  original Job remains failed without a receipt. See the
  [restore check](tmp/tasks/dev/priority-waits-0158-20261127-TA2nSr/README.md). The 18:21 UTC
  writer succeeded. A native reader on a separate node verified both private object versions.
  Both Prometheus replicas and the public endpoint report the same success time. The 17:21
  archive keeps its original version and hash. See the
  [18:21 writer and reader](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/central-1821.md).
  The 19:21 UTC writer and its independent reader also passed. All three monitoring endpoints
  report the native success time. See the
  [19:21 scheduled backup and exact versions](tmp/tasks/dev/east-audit-restore-1831-20261126-0qgtGN/next-central/README.md).
  The 20:21 UTC writer and exact-version reader passed. The replicas recorded the new
  completion one rule evaluation apart. The public endpoint briefly returned the earlier value
  and then agreed with both replicas. See the
  [20:21 backup and scrape timing](tmp/tasks/dev/central-2021-20261126-K527ai/README.md). The
  local image logs each Central HTTP 302 with its operation, attempt, Location class, and valid
  request IDs. Publish it through GitLab CI and qualify the pinned image on a scheduled backup.
  See the [redirect checks](tmp/tasks/dev/central-redirect-evidence-20261126-gwqyyA/README.md).
  Unsigned HEAD requests reproduced Central redirects from three clients. A matched-address
  check returned three Central redirects and HTTP 200 for every West and East request. The
  Central HAProxy backend and server counters rose in the receipt PUT and matched HEAD windows.
  The matched HEAD peer maps to an HAProxy Pod with one new 3xx from `srv002`. The gateway
  owner needs request logs and the server slot mapping to identify the HTTP 302 responses.
  Preserve existing private versions and placement exclusions. See the
  [ingress and response counter comparison](tmp/tasks/dev/central-route-1950-20261126-aEyc9h/README.md),
  [16:21 writer and exact-version readback](tmp/tasks/dev/node-review-1629-20261126-GNePp2/central-1621.md),
  [15:21 backup and replica timing](tmp/tasks/dev/central-lag-east-1524-20261126-E8VDTp/README.md),
  [14:21 writer and local readback](tmp/tasks/dev/central-audit-1421-20261126-BSJaUp/README.md),
  [13:21 writer and local readback](tmp/tasks/dev/urgent-alert-recheck-1313-20261126-YWDNBk/README.md#central-audit-backup),
  [11:21 writer and local readback](tmp/tasks/dev/central-audit-1121-20261126-ap1B47/README.md),
  [10:21 writer and local readback](tmp/tasks/dev/central-audit-1021-20261126-2a5mwru8/README.md),
  [09:21 writer and local readback](tmp/tasks/dev/central-audit-0921-20261126-i_ujq7vm/README.md),
  [twelfth scheduled run and reader](tmp/tasks/dev/central-audit-0821-20261126-mTBK46/README.md),
  [eleventh scheduled run and reader](tmp/tasks/dev/central-audit-0721-20261125-AbkABU/README.md),
  [tenth scheduled run and reader](tmp/tasks/dev/central-audit-0621-20261125-zRG5pU/README.md),
  [ninth scheduled run and reader retry](tmp/tasks/dev/central-audit-0521-20261125-e1u90O/README.md),
  [eighth scheduled run](tmp/tasks/dev/central-audit-0421-20261125-JIATpT/README.md),
  [seventh scheduled run](tmp/tasks/dev/central-audit-0321-20261125-yK6Vbs/README.md), the
  [sixth scheduled run](tmp/tasks/dev/central-audit-0221-20261125-weNYAk/README.md), the
  [fifth scheduled run](tmp/tasks/dev/urgent-0108-20261125-fC5QOD/README.md#central-audit-backup),
  the [fourth scheduled run](tmp/tasks/dev/central-audit-0021-20261125-QOBVzY/README.md), the
  [unsigned redirect and regional controls](tmp/tasks/dev/central-s3-transport-20261125-5bKfGT/README.md),
  [second scheduled run](tmp/tasks/dev/central-audit-followup-20261125-a4hqOt/README.md) and
  the
  [redirect and recovery checks](tmp/tasks/dev/central-audit-redirect-20261125-LBgaoN/README.md).
  The November 28 01:21 UTC backup completed on the reviewed image. A separate reader verified
  both exact private versions and restored both tables. Both monitoring replicas and the public
  route matched the native completion by 01:23:18 UTC. See the
  [scheduled restore and scrape timing](tmp/tasks/dev/central-audit-0121-20261128-iRUXzy/README.md).
  The 03:21 UTC backup also passed. An independent reader verified both private object versions
  and restored both tables. Both named replicas and the public route recorded the native
  03:22:04 UTC completion by 03:23:39 UTC. See the
  [exact object, restore, and monitoring checks](tmp/tasks/dev/central-audit-0321-20261128-278vZocW/README.md).

<!-- working-on: Reconcile the failed East Dagster artifact backup. -->

- [/] Reconcile the failed East Dagster artifact backup. The November 24 catch-up matched
  134,537 files and found one checksum difference. The next scheduled Job failed and its Pod is
  absent. A read-only East Job completed a full comparison with the unpublished catch-up
  receipt. It matched 134,537 files and found no missing files. The only difference is the
  newer East survey journal. The November 23 published receipt points to a retained zero-filled
  journal. The CronJob now copies and hashes one snapshot of the selected journal. The full
  gate and an isolated rclone fixture passed. The 20:13 Pacific writer omitted the live journal
  because its mtime was less than one hour old. The candidate selects the journal regardless of
  age and retains the bulk age filter. The full gate and native test passed. The live CronJob
  uses the corrected command. A stable read found different journal hashes. The East journal is
  dated November 24, and the West journal is dated November 26. Both contain nonzero data. A
  full West read at 12:05 UTC parsed all 55 product records. The June 8 Big 2 product retains a
  metadata Job failure. All 20 sampled direct ODM batch runs succeeded. The original writer
  finished at 11:45 UTC after matching all 136,064 files in its bulk receipt. That receipt
  omits the journal. The independent East reader finished at 16:53 UTC. It matched all 136,064
  files in that receipt with zero differences. The updated local watcher saves admission
  evidence before creation. It can resume an existing reader after a lost response. The
  original November 27 04:13 UTC writer started with the reviewed journal-inclusive template
  and became Ready on Fullerton. The local writer and reader reject a journal that lacks the
  opening JSON brace. The writer keeps the previous journal, receipt and success marker on
  rejection. The independent reader plan includes the guard. The original writer completed at
  11:20:26 UTC and reported 137,036 matching files. The independent reader finished at 11:36:42
  UTC with the East claim mounted read-only. It matched all 137,036 file checksums, verified
  the single survey journal and its opening JSON brace, and reported zero differences. The
  writer guard is live on the idle CronJob. Verify the November 28 04:13 UTC run and its
  independent readback. See the
  [live writer guard and observer](tmp/tasks/dev/continued-waits-1643-igcjLfYc/east-dagster-guard.md),
  [qualified readback](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/qualified-1127.json),
  the
  [reader admission](tmp/tasks/dev/kafka-native-cpu-FJ0SzlrE/east-dagster-reader-admitted.json),
  the [journal guard checks](tmp/tasks/dev/east-journal-header-0557-OZkpqDN8/README.md), the
  [native startup checks](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/scheduled-writer-start.md),
  the
  [readback handoff tests](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/README.md),
  [bulk readback](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/README.md),
  [West journal and Dagster checks](tmp/tasks/dev/reference-terminal-1202-20261126-15sHUA/README.md#west-survey-journal-and-east-readback),
  [original writer completion](tmp/tasks/dev/east-survey-selection-20261125-C3Wj2h/README.md#original-writer-completion),
  [current writer check](tmp/tasks/dev/urgent-recheck-1126-20261126-JgqNGb/README.md#east-dagster-backup),
  [journal selection repair](tmp/tasks/dev/east-survey-selection-20261125-C3Wj2h/README.md),
  the
  [backup audit](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#east-dagster-artifact-backup)
  and the
  [completed comparison](tmp/tasks/dev/urgent-live-20261125-Q8yWGc/README.md#east-dagster-artifact-comparison).

  An East-only Job matched the November 27 journal checksum and parsed the full JSON. The
  journal contains 55 products, including one recorded failure. The November 28 observer is
  active. See the
  [full journal read](tmp/tasks/dev/east-journal-full-parse-2317-wgnjik/README.md).

- [x] Recover the Central regional artifact copy after the November 23 signature failures. The
      scheduled writer used the published fallback, checked all 177 affected keys and restored
      two. It compared 83,349 compute logs and eight approval archives. A separate Central-only
      Job read all 83,349 logs and verified all eight archive hashes. The two restored versions
      also passed an exact private read. See the
      [scheduled recovery and full readback](tmp/tasks/dev/central-artifacts-finished-0728-20261125-qptwHz/README.md)
      and the
      [fallback verification](tmp/tasks/dev/urgent-central-copy-20261125-uvo9J2/README.md#central-copy).

- [/] Trace the archived Splat worker files before packaging them. The trainer runtime owns the
  archived `prepared_cache.py` behavior. The maintained feature checker matched a
  `raw_database_binding.py` version on nine fixtures. A digest search of 16,139 script blobs
  reachable from local Git refs found no further exact matches. Verified layers from two COLMAP
  runner digests contain the known exact `pipeline_common.sh` match. A check of 39 layers that
  copy Splat source and ten local candidate files found no additional matches. Nine retained
  ConfigMaps contain 11 exact archived versions. Eight of the 11 need a tracked source match.
  All 36 live entries still match their archived bytes. Exact blob checks across the three
  local Git repositories found the same three matches. The maintained geometry worker matches
  the archived scalar geometry and CLI outputs on 13 controls. The COLMAP build context now
  stages that checker and runs its CLI during the image build. The archive test runs without
  the checkout. The native build passed its CLI check and verified the geometry file in the
  image archive. The COLMAP review job uses this context through GitLab CI. Obtain the CI
  receipt and verify its exact image before replacing a runtime reference. Four suspended
  bundle adjustment Jobs mount the checkpoint files. Fixture controls verify the archived
  SQLite snapshot, input staging, and byte-exact model restore. The COLMAP context now stages a
  maintained mapping-only database worker. The isolated CLI matched the archive receipt and
  database bytes. The native build verified the packaged source hash and passed the Linux
  SQLite fixture. The checkpoint command snapshots committed SQLite rows and verifies staged
  bytes. The original bundle adjustment fixture produced the same receipt with the maintained
  command. The native build verified the packaged checkpoint source and passed the Linux
  committed-WAL and file-copy checks. Obtain the GitLab image and qualify its exact digest. The
  maintained model-delta writer produces byte-identical patches and receipts. Both readers
  restore the fixture from either package. The maintained input worker matches archived
  receipts for all three profiles and moves the solver summary with its original bytes. The
  complete native image passed staging and delta restore on the verifier that lacks the libc
  rename wrapper. It also rejected invalid destinations before publishing priors. The
  maintained CPU restore worker produced byte-identical archived outputs with native COLMAP and
  rejected changed calibration. The native build verified all four packaged source hashes and
  passed the exact archive comparison, retry, and calibration checks. Obtain and verify the
  GitLab image. All 11 archived workers have tracked sources. The nine maps have 33 Job
  references, including 23 suspended Jobs. Both retained inputs match the approved 1,366-image
  list. The CPU-only West CephFS probe returned `EINVAL` when the helper tried to publish a
  directory at an unused path. The CPU restore now links verified files without replacing
  existing outputs. It publishes the result after it syncs the model and receipt. The exact
  source and the no-push image passed archive and retry checks on both CephFS compute parents.
  GitLab job 199346 published the reviewed inputs. Nine installed worker source files match the
  release commit. An isolated run of the published image on ext4 matched all five model files
  and both side receipts byte for byte. The result receipt differs only in the order of the
  model keys on ext4. The exact published image later passed the strict comparison on both West
  CephFS paths, including byte-exact result receipts, retry and conflict checks. Preserve the
  suspended Jobs and their original inputs. Their CASPAR command needs solver options that the
  published CPU restore image rejects. A local build on the retained solver base kept the same
  executable SHA-256, staged all nine released sources, and parsed the CASPAR command. GitLab
  job 199717 published the dedicated CASPAR image. The receipt matches the release commit and
  build inputs. The pinned solver passed a native GPU check on a synthetic PINHOLE model. The
  CUDA-disabled control failed before model creation. Qualify both approved dataset bindings
  before switching any retained Job reference. See the
  [CI and placement checks](tmp/tasks/dev/caspar-ci-replay-0100-anpbux/README.md). The November
  26 read matches all four frozen specs and both approved image lists. No Pod mounts the
  original claim. The read-only check passed on two synthetic model roots. NRP denied the
  unchanged live plan at 02:03 UTC. The November 27 17:28 UTC server dry run admitted the same
  diagnostic with a fresh name. The four held Job UIDs and specifications still match. Release
  still requires approved input bindings and native checks on those datasets. The original
  claim remains Bound. See the
  [current admission and held Job checks](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/caspar.md),
  [02:03 UTC admission denial](tmp/tasks/dev/priority-waits-0203-20261127-nB94p4/README.md#waiting-work),
  [readback plan and fixture](tmp/tasks/dev/caspar-readback-2240-20261126-U6n1iR/README.md),
  [live input bindings and holds](tmp/tasks/dev/urgent-2233-20261126-j1j1WZ/README.md),
  [CASPAR entry point and build checks](tmp/tasks/dev/caspar-entrypoint-1813-20261126-cHnyTb/README.md),
  [native published-image verification](tmp/tasks/dev/readback-admission-1745-20261126-pQU4zR/colmap.md),
  [published runtime and receipt comparison](tmp/tasks/dev/colmap-runtime-1303-20261126-lyG9vB/README.md),
  [CI receipt and package check](tmp/tasks/dev/colmap-ci-0919-20261126-uQN7eT/README.md), the
  [CephFS publication checks](tmp/tasks/dev/splat-ba-cephfs-20261125-kn36z9/README.md), the
  [retained input and filesystem checks](tmp/tasks/dev/splat-ba-retained-20261125-65rsQY/README.md),
  the [CPU restore checks](tmp/tasks/dev/splat-ba-restore-20261125-yxv9jh/README.md), the
  [BA input checks](tmp/tasks/dev/splat-ba-input-20261125-2LQuJ7/README.md), the
  [model delta verification](tmp/tasks/dev/splat-model-delta-20261125-1mMAAM/README.md), the
  [checkpoint file verification](tmp/tasks/dev/splat-checkpoint-files-20261125-7Mq2i2/README.md),
  the
  [mapping worker verification](tmp/tasks/dev/splat-mapping-worker-20261125-ohF5lJ/README.md),
  the
  [geometry image context](tmp/tasks/dev/splat-colmap-geometry-package-20261125-0LStB5/README.md),
  the
  [geometry and checkpoint checks](tmp/tasks/dev/splat-worker-source-ownership-20261125-tGQ8zx/README.md),
  the
  [Git object check](tmp/tasks/dev/splat-git-object-audit-20261125-dSf8fY/git-object-audit.json),
  [live provenance check](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-worker-provenance),
  [targeted layer check](tmp/tasks/dev/urgent-checksum-20261125-KdqUKq/README.md#archived-splat-workers),
  [image evidence](tmp/tasks/dev/urgent-runtime-20261125-bVpHGD/README.md#archived-splat-workers),
  [Git search results](tmp/tasks/dev/urgent-20261124-jIn6Jf/splat-history-scan.json) and the
  [Splat source trace](tmp/tasks/k8s/cvat-scheduled-backups-20261120/source-trace-20261121-s0qlWu/README.md).
  - The read-only West check verified all five approved model files at each CASPAR root. Only
    14 of 1,307 registered images in the performance model and 13 of 1,270 in the recovery
    model match the shared 1,366-name list. Basename and case comparisons did not add matches.
    Recover the correct approved model and image-list bindings before testing those datasets or
    release of the four suspended Jobs. See the
    [native input and registration results](tmp/tasks/dev/admission-recovery-0756-Z6opRLfg/caspar.md).
  - The staged roots contain only source 0006. The approved list covers sources 0006, 0007
    and 0008. The original balanced scene contains the same list by hash. Its retained GPU
    model registers 1,337 names and fails the 0006 evaluation coverage check. The temporal
    repair v4 model registers 1,348 approved names and passes the native camera screen. It uses
    OPENCV cameras. Prepare a new qualification input from that model before changing a held
    Job. See the
    [original scene and model checks](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/README.md).
  - The first isolated undistortion reached its 12-minute time limit. The full retry retains
    one CPU, 2 GiB and the original read-only claim. Kubernetes evicted it after its temporary
    output exceeded 3 GiB. The new Job reached Ready with 6 GiB of scratch and the same CPU,
    memory and input. Its observer tracks scratch use and the final receipt. All four
    production Jobs retain their original specifications and remain suspended. See the
    [eviction and retry](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/README.md#scratch-capacity-retry).
  - [x] Verify the read-only PINHOLE conversion of the temporal CASPAR model. The 6 GiB
        diagnostic completed at 10:19:31 UTC and verified all 1,348 registered images. The
        camera screen passed and all five model files have SHA-256 receipts. The four
        production Jobs remain suspended pending approval and verification of their input
        bindings. See the
        [independent receipt](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/caspar-pinhole-scratch6-independent.json).
  - [x] Qualify the published CASPAR solver on the retained temporal repair candidate. A
        separate reader checked the five input hashes. Native GPU adjustment preserved all
        1,348 image bindings and fixed calibration. Mean reprojection error fell from 0.825623
        to 0.813154 pixels. The four held Jobs still need their approved input bindings. See
        the
        [full model verification](tmp/tasks/dev/caspar-retained-solve-0246-20261128-HfvOX45s/README.md).

- [/] SKIP: Further reception evidence is needed to assign the cause of 706 historical
  positions absent from searched gateway frames. The timing contains repeated five-minute
  spacing, with 696 positions before October 22 and ten afterward. New CRC-invalid capture
  supports future diagnosis but cannot recover previously discarded frames. Keep RF,
  transmission and gateway forwarding causes separate. The seven authenticated historical
  application omissions remain preserved without backfill. See the
  [timing and limits](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- [x] Verify CVAT autoscaler recovery after the 16:00 UTC Redis replacement. Both Job attempts
      received connection refusals. The new Redis Pod became Ready at 16:01:23 UTC. The next
      Job completed at 16:01:42 UTC and the public API returned HTTP 200. The old Redis host
      rebooted shortly afterward. The available records do not identify what stopped the old
      Pod. See the
      [Job, Redis, and host checks](tmp/tasks/dev/batch-name-only-1612-20261126-jUXBsv/cvat/README.md).

- [x] Keep CVAT autoscaler off Chase CI-07 after two deadline failures. The next three
      scheduled Jobs completed on other nodes in 23, 26 and 33 seconds. The existing bridge,
      watchdog and Dagster holds remain. Review the CVAT hold by December 2 and require a
      normal autoscaler Job on the node before release. See the
      [deadline and scheduled checks](tmp/tasks/dev/cvat-chase07-1515-20261126-ZWptiI/README.md).

- [x] Qualify CVAT import-worker autoscaler recovery after the November 25 node failures. Three
      Jobs failed on `oru.gp-argo.greatplains.net` before the exclusion. The latest three
      scheduled Jobs passed on eligible nodes under the same 300-second deadline. Prometheus
      recorded 170 success-time updates in three hours. Redis and Kvrocks were ready with zero
      restarts. Retain the exclusion and its December 2 review date. See the
      [recovery check](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#cvat-autoscaler-recovery).

- [x] Protect both ChirpStack dead-man schedules after three deadlines on
      `prp-gpu-2.t2.ucsd.edu`. The shared placement profile now excludes the node. The first
      three scheduled Jobs for each CronJob passed in 4 to 13 seconds. Review the hold on
      December 2. See the
      [placement and native Job checks](tmp/tasks/dev/deadman-placement-0725-20261125-rUj3eh/README.md).

- [/] SKIP: Diagnose four November 26 scheduled Job deadlines from platform logs. Three 07:05
  UTC Jobs ran on Haosu-09 with cached images. Their Pods share a taint eviction cancellation
  at 07:10:09. The 07:00 bridge Job on `k8s-gpu-1.ucsc.edu` spent nearly its entire deadline
  waiting for image pulls. All four schedules later passed. Get kubelet and runtime logs for
  both nodes from 06:59 to 07:12 UTC. The outage and bridge freshness notification records are
  available. See the
  [deadline and delivery audit](tmp/tasks/dev/replica1-replay-0711-20261125-MxMMaO/README.md).

- [x] Verify PurpleAir delivery recovery after its 08:50 UTC Job reached the deadline. The
      delayed 09:00 UTC Job started one second after the earlier Job reached terminal failure.
      It completed in nine seconds and recorded accepted writes to InfluxDB and ThingsBoard.
      See the
      [native attempts and recovery checks](tmp/tasks/dev/deadline-pair-0859-20261126-8FTdxQ/README.md).

- [x] Verify recovery of PurpleAir access to the primary InfluxDB Service. Fresh clients had
      timed out at both the Service and Pod addresses. Kubernetes replaced the primary on its
      original node and 50 GiB claim. The replacement became Ready in 61 seconds. West's 12:45
      snapshot failed during startup. The 12:50 and 13:00 collectors wrote to both sinks. West
      and Central stored new snapshots at 13:00 and verified both exact snapshots at 13:07. The
      watchdog passed eight checks. SMTP accepted the West recovery at 13:05:14 UTC. The
      earlier restart request is withdrawn. See the
      [recovery and replacement evidence](tmp/tasks/dev/influx-network-recovered-1244-KtNmshrW/README.md)
      and the
      [failed attempts and connection tests](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md).

- [/] SKIP: Determine why fresh Pods lost access to the InfluxDB primary on
  `node-2-6.sdsc.optiputer.net`. Both replicas saw the node and its Calico Pod alternate
  readiness. Kubernetes recorded taint eviction events and replaced the primary on the same
  node. Two Multus socket refusals delayed the new Pod. Compare the exact Pod UIDs and times
  with the platform's kubelet, Calico and Multus logs. The alternate placement and a separate
  Ceph mount passed preflight. See the
  [network and replacement evidence](tmp/tasks/dev/influx-network-recovered-1244-KtNmshrW/README.md)
  and the
  [alternate placement preflight](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md#alternate-node-check).

- [/] SKIP: The Haosu-07 image pull delays need platform runtime logs. The November 25 13:28
  Pacific CVAT autoscaler had 12 seconds left after startup. A later Central backup reader
  missed its deadline on the same node. Its image pull took 403 seconds including wait time.
  Both Prometheus replicas show that a 424-second pull of a 10 to 20 GB image overlapped the
  reader's wait. The node then reported disk pressure and removed 47 images for space. Two
  scheduled CVAT Jobs subsequently completed on the node. Ask the platform owner for kubelet
  and runtime logs for both pull windows and the effective pull configuration. See the
  [Central reader recurrence](tmp/tasks/dev/haosu-recurrence-20261125-aGOzJs/README.md).

  The original CVAT Job reached its deadline after its image pull took 256 seconds including
  waiting. The same node recorded 44 image removals for space after the image was last seen
  cached. A PurpleAir pull waited more than two minutes. A separate 144-second runtime pull
  overlapped the CVAT request. On Sphinx, a Dagster pull waited 143 seconds and started as the
  autoscaler pull ended. The 14:24 Pacific scheduled Job completed on Haosu-07. See the
  [image pull evidence](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/README.md) and
  the [same-node recovery](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/haosu-cvat.md).

- [/] SKIP: The PAS registry timeout needs platform resolver and runtime logs. The November 25
  scheduled CVAT Job and a separate pinned-image probe on `pas.minn.net.internet2.edu` timed
  out at `128.206.234.79:443`. An unchanged DNS control on the node resolved `163.253.29.25`
  and received HTTP 401. Ask the platform owner to trace both kubelet pull attempts. The CVAT
  autoscaler excludes the node. Review the hold on December 2. Require the original pinned
  image pull and autoscaler Job to pass on the node before release. The next three scheduled
  Jobs finished in 16 to 17 seconds. The public API returned HTTP 200. See the
  [recurrence and placement check](tmp/tasks/dev/pas-registry-followup-20261125-eFAwnY/README.md)
  and the
  [original failure](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/registry-address-followup.md).

  The November 27 01:21 UTC Central backup hit the same registry address and port on PAS.
  Kubernetes marked the original Job failed at 01:36:08 UTC. Both Prometheus replicas and the
  public endpoint saw the terminal failure. The 02:21 UTC backup passed off PAS with
  independent readback. Keep the PAS hold until both original workloads pass their node checks.
  See the
  [02:21 placement and readback](tmp/tasks/dev/priority-waits-0221-20261127-2jMXYX/README.md)
  and the
  [terminal result](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/original-central/README.md).

- [x] Verify the CVAT autoscaler after excluding `gp-argo.usd.edu`. The 14:31 Pacific Job
      reached its deadline before sandbox readiness. Kubelet reported a reserved init name and
      a sandbox kill timeout. The Job took another 231 seconds to become terminal. The live and
      maintained placement now exclude this host from future autoscaler Jobs. Three scheduled
      Jobs completed on eligible hosts in 19 to 28 seconds. Both autoscaler alerts cleared on
      each Prometheus replica and the public endpoint. See the
      [placement and recovery evidence](tmp/tasks/dev/cvat-gp-sandbox-20261125-LZtOG1/README.md).

- [/] SKIP: Explain the 18:20 Pacific CVAT autoscaler Pod exit from kubelet and runtime logs.
  The main container ran for 15 seconds and exited 255 with reason `Unknown`. Both image pulls
  passed. The observer captured empty logs. Both Prometheus replicas recorded the replacement
  Pod and successful Job completion on the same node. Neither replica recorded a Job failure
  alert, and the delivery archive has no notification for the retry. Both replicas record a
  02:16 UTC host reboot onto a newer kernel and a 02:18 kubelet start. Node counters show
  sandbox start and stop errors around the Pod exit. Get kernel, kubelet and runtime logs for
  November 26 from 02:10 to 02:25 UTC. See the
  [host and runtime evidence](tmp/tasks/dev/cvat-exit255-followup-20261125-jbFBgv/README.md),
  the [Pod retry evidence](tmp/tasks/dev/cvat-autoscaler-recurrence-20261125-tGuIAn/README.md)
  and the
  [alert audit](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/cvat-alert-audit.md).

- [/] SKIP: The older CVAT autoscaler failures still lack some original Pod logs and a proven
  Redis fsync cause. Preserve the captured logs and events. Reopen runtime diagnosis if
  failures recur. The current Redis Pod reports 206 slow-fsync warnings and successful AOF
  writes. One warning preceded application startup for the 04:48 UTC timeout. Neither of the
  two captured deadline Jobs overlapped a warning after application startup. Two Jobs that did
  overlap warnings completed. Keep the original logs for future comparison. The exact West
  version search found no archives for three older deadline failures and the exit-255 Pod. See
  the
  [older Job and Pod search](tmp/tasks/dev/cvat-autoscaler-archive-20261126-QEaazP/README.md)
  and the
  [fsync timing check](tmp/tasks/dev/cvat-redis-fsync-followup-20261125-hBckLv/README.md), the
  [repeat failures](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#cvat-autoscaler),
  the [deadline evidence](tmp/tasks/dev/urgent-20261124-jIn6Jf/README.md#cvat-autoscaler) and
  the [Redis checks](tmp/tasks/k8s/redis-resume-20261117/spot-check-20261123-nkwudF/README.md).
  On November 27 Haosu-05 refused a containerd connection. A new autoscaler Job reached its
  deadline after the worker logged an empty queue. The next three scheduled Jobs completed.
  Obtain the platform logs from 20:51 to 20:59 UTC for the missing container task and delayed
  Pod removal. See the
  [new runtime and recovery evidence](tmp/tasks/dev/cvat-sandbox-2052-PvoyGM/README.md).

  The 22:02 UTC failure on SDSC node 2-9 followed a kubelet restart. CVAT and GitLab runner
  image pulls each waited about 314 seconds. A later same-node CVAT check passed with the
  images cached. Obtain the platform kubelet and runtime logs from 21:53 to 22:08 UTC to
  identify what held both pulls. See the
  [restart and paired pull evidence](tmp/tasks/dev/cvat-node29-pull-timeline-2214-CgAV45/README.md).

- [x] Capture the CVAT autoscaler's slow Pods and verify a placement hold. Three Jobs reached
      the five-minute deadline on `sdsmt.gp-argo.greatplains.net`. The two latest Jobs used
      cached images and started the main container with 12 and 38 seconds left. Exclude the
      node from this autoscaler and review on December 2. The next three scheduled Jobs
      finished in 17 to 25 seconds. The public API returned HTTP 200. See the
      [placement check](tmp/tasks/dev/cvat-sdsmt-placement-20261125-tKlrUC/README.md) and the
      [original deadline and alert audit](tmp/tasks/dev/wait-skip-live-20261125-5F6kQL/README.md).

- [/] SKIP: The readings API standby's initial HTTP stall has no established cause. Diagnose
  the two probe-triggered restarts from new recurrence evidence before selecting a database
  repair. Historical metrics show no OOM or sustained CPU or memory exhaustion. Private
  failure-phase and runtime diagnostics are now active. On November 25 six direct health
  requests passed within five seconds. Both Prometheus replicas showed no failed liveness
  samples in four hours. On November 26 both replicas recorded about 5,760 successful probes
  over 24 hours and no failed-probe samples. The public read and the API Pod's standby service
  checks passed. The public client also downloaded 21,635 readings in three pages. All six
  five-second Pod health checks passed. The original request parameters and runtime samples are
  unavailable. Keep the historical stall open for matching recurrence evidence. See the
  [three-page download and probe checks](tmp/tasks/dev/standby-download-recheck-20261126-x7wEqb/README.md)
  and the
  [24-hour and service-path checks](tmp/tasks/dev/standby-recheck-1708-20261126-wlvwYk/README.md).
  Preserve previous logs, query activity and exact container identities on recurrence. Preserve
  probes, limits, source downloads and scientific results. See the
  [probe check](tmp/tasks/dev/urgent-standby-20261125-dQuCZQ/README.md#standby-health) and the
  [failure metrics](sensors/influxdb/public_api/README.md#upstream-failure-evidence).

- [x] Compare soil-sensor responses across rainfall events after October 31 and during the
      previous winter and spring. Check 19 recorded storms and 20 soil-water channels, with
      matching temperature and conductivity. Sixteen onsets pass the rain-coverage screen.
      Verify repeated decreases at P upslope and F downslope channel 2. Keep probe, season and
      response window separate. All 36 complete input files match their hashes. Eight numerical
      controls and all 20 original October 31 comparisons pass. Preserve source values, quality
      exclusions, dormant-device scope and Google reports. Separate historical matric source
      capture is now complete. Calibration and framing exclusions remain. The existing rainfall
      analysis is unchanged. See the
      [comparison](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- [/] SKIP: Local logger command, cut and timing readbacks are needed. Diagnose incomplete
  matric-temperature responses and recover only supported values. Scheduled radio bodies remain
  limited to ten or eleven bytes. A nonpersistent LoRaWAN test identifies B North as TEROS22
  firmware 1.00 and returns a complete 17.4-degree temperature with verified legacy and CRC6
  checksums. The documented LoRaWAN interface cannot dump saved command, DATACUT and timing
  settings. Obtain those settings through a supported local or separate diagnostic path before
  a one-unit capture repair. Leave unrecoverable temperatures missing and preserve quality
  flags. Qualify the 6,371-row source-framing cohort before changing parser rules or
  interpreting those values. See the
  [source control](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md),
  [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md) and
  [wire review](tmp/tasks/sensors/teros22-decoder-review-2026-11-11/README.md).

- [/] SKIP: Four local configuration readbacks and one-unit bench qualification are needed.
  Diagnose the existing TEROS22 logger and decoder setup, then prepare the capture fix before
  configuring and deploying new matric sensors. The offline candidate, exact-base codec, packet
  verifier, commissioning procedure and rollback requirements are prepared. All 104 focused
  tests, types and both reviews pass. Replay preserves values and quality flags across 821
  retained packets. No live codec, logger setting or source data changes. Obtain all four
  installed-setting readbacks, verify power and radio capacity, pass release qualification and
  prove complete scheduled capture on one unit before activation. Commission each new unit
  before deployment. Preserve missing-temperature flags, calibration uncertainty and Google
  reports. See the [commissioning procedure](sensors/chirpstack/TEROS22_COMMISSIONING.md) and
  [preparation evidence](tmp/tasks/sensors/teros22-fix-preparation-2026-11-12/README.md).

- [/] SKIP: Physical inspection and a reference comparison are needed. Investigate PurpleAir
  A/B particulate disagreement. The 324 checked live samples match all four public PM2.5
  estimate fields exactly. Channel B was downgraded in five October 17 observations, with
  confidence of 16 to 18 percent. On-device and cloud values also disagree. Correction and
  installation-condition validation require physical inspection and a reference comparison.
  Keep both channels and estimate variants separate. Local agreement limits and figures are
  retained without Google report edits. See the
  [diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md).

- [/] SKIP: Fresh NFC reads and colocated reference measurements are needed. Investigate
  persistent CO2 offsets before interpreting slope effects. All 223 checked packets, including
  all eight minima, match independent payload decoding and public values. P remains -103 ppm
  across 1,005 paired hours. August NFC records do not establish November settings or
  calibration history. Exposure validation and supported correction require fresh NFC reads and
  a colocated reference comparison for P, B North and F. Preserve original values and Google
  reports. See the [diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md).

- [/] SKIP: Exact installed-timer readbacks are needed. Diagnose unequal report counts hidden
  by nearly complete hourly coverage. Add shared observation-count tables to both report paths
  and preserve existing values and quality exclusions. All 17,911 selected public values match
  retained archive reports. All three sink ledgers are complete for that cohort. Frame counters
  contain 6,199 unobserved positions. Fresh gateway controls and dated received-frame
  exceptions prevent a universal RF-loss claim. Exact installed-timer readback and unique
  RF-versus-forwarding attribution remain unverified. No supported setting change is
  identified. Retain count and sampling-sensitivity evidence without Google report edits. See
  the [implementation and diagnosis](tmp/tasks/sensors/report-counts-2026-11-12/README.md).

### Priority

- [x] Restore InfluxDB reverse reconciliation. The Deployment uses the verified image from
      GitLab job 199714. Two live reverse scans completed without errors. Both forward
      watermarks advanced and the repair limits matched. See the
      [release and live checks](tmp/tasks/dev/influx-runtime-ci-replay-0046-0c2hfa/README.md).

- [x] Explain the 245% Kafka memory value in the NRP portal. The portal query adds the RSS
      medians for six container lifetimes. The active container's median is 41% of its request.
      Its cgroup recorded zero OOM events. See the
      [portal replay](tmp/tasks/dev/kafka-policy-0147-YwHxQO/README.md).
- [/] Correct Kafka memory accounting in the NRP portal. The new container raised the reported
  value to 284%. The current-container query gives 41% across all three monitoring routes. The
  correction passed the regression and full upstream test suite. NRP needs to deploy it. The
  live Kafka StatefulSet excludes the affected node for future replacements. All three broker
  identities stayed the same. See the
  [patch and rollout evidence](tmp/tasks/dev/kafka-accounting-fix-0232-20261128-yZiDSDRl/README.md).
  The next liveness restart added another container history. The portal calculates 323.57% from
  eight container lifetimes. The current container alone gives 37.66% median RSS and recorded
  zero OOM events. See the
  [03:56 UTC sample](tmp/tasks/dev/purpleair-replay-0350-20261128-XI2cXlUZ/kafka-memory-0356.json).

- [/] Restore stable ThingsBoard Kafka replication during Ceph I/O stalls. On November 28 all
  three brokers stayed Ready while 653 partitions lost replicas and up to 622 fell below
  minimum ISR. The controller timed out on broker heartbeats. All three broker volumes use the
  `rook` RBD pool, and that Ceph cluster reported slow operations. NRP storage operators need
  to check the slow operations. Verify stable Kafka replication and a successful scheduled
  PurpleAir delivery afterward. See the
  [live checks](tmp/tasks/dev/kafka-accounting-fix-0232-20261128-yZiDSDRl/README.md#live-recheck).

  - Both monitoring replicas identified four down OSDs on two NotReady UCR hosts. All three
    Kafka mounts match their exact CSI handles. Broker 0 lost readiness, and the 03:33 UTC
    check found 653 partitions below minimum ISR. See the
    [RBD and host evidence](tmp/tasks/dev/kafka-rook-0327-20261128-ll8LUZPJ/README.md).
  - [x] Restore 13 exact PurpleAir records from the 02:50 through 03:40 UTC Jobs. The 03:50
        scheduled job delivered to both stores. One guarded replay restored all 13 records.
        Both ThingsBoard database copies and the InfluxDB primary match the original hashes.
        See the
        [scheduled and replay evidence](tmp/tasks/dev/purpleair-replay-0350-20261128-XI2cXlUZ/README.md).
  - [x] Restore both exact observations from the 02:40 UTC PurpleAir run. Three archived Pod
        reports matched their original UIDs. One guarded request restored both observations.
        Both ThingsBoard database copies match the original hashes. See the
        [archive and replay evidence](tmp/tasks/dev/purpleair-archive-qualified-0240-20261128-8CZ7VMYW/README.md).

- [x] Qualify and deploy a 12 GiB memory budget for the East and Pacific TimescaleDB standbys.
      The native promotion fixture peaked at 5.74 GiB without OOM events. Both replacements
      caught up over TLS on their original claims and matched the same warm read. See the
      [promotion and rollout evidence](tmp/tasks/dev/database-sizing-0121-lACr1W/README.md).

- [/] Review overdue node exclusions against their original workloads. The live registry
  matches Git. On November 25 the reviewer found 56 due node entries and three due process
  entries. A native Job using the weekly template returned the same list and the expected
  exit 1. On November 26 the reviewer found 57 node entries and four process entries. The two
  newly due GPU holds have platform `NoSchedule` taints on Chase CI 01 and Haosu-21. Their
  original workload probes remain blocked. The November 23 scheduled Pod reached a terminal
  error. Its logs have expired. See the
  [newly due GPU rules](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md). Both
  replicas also reported zero allocatable GPUs and two `NoSchedule` taints on Haosu-22. Cisco1
  and `bak-hpc1.csub.edu` reported Ready and had no blocking taints. The NRP account
  utilization gate denied the 100-millicore reviewer dry run at 16:30 UTC. After admission
  recovered, the native reviewer matched the local report for all 57 node and four process
  entries. The diagnostic wrapper advanced the CronJob's success time while the reviewer still
  reported overdue entries. Both replicas cleared the stale alert, and SMTP accepted a recovery
  email. Use standalone Jobs for future diagnostics and verify the next natural schedule. The
  wider audit matched 47 recorded success times to scheduled Job evidence. Three older success
  times still lack supporting Job records. Keep each hold until its workload passes. See the
  [54-CronJob audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership),
  [schedule and alert audit](tmp/tasks/dev/node-review-2325-20261126-tJeMSA/README.md), the
  [native reviewer output](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/reviewer.md) and
  [current review and admission checks](tmp/tasks/dev/node-review-1629-20261126-GNePp2/README.md).
  The standalone November 27 reviewer matched all 57 node entries and four process entries in
  the local report. It had no CronJob owner. The weekly schedule retained its prior success
  time. See the
  [native reviewer result](tmp/tasks/dev/admission-recovery-0756-Z6opRLfg/reviewer.md).
  November 25 metrics showed 37 Ready hosts without a reported blocking condition, taint or
  scheduling flag. Sixteen other Ready hosts had a blocker. Six hosts lacked Ready
  confirmation. Cisco1 passed the idle CVAT autoscaler read in 187 seconds. Cisco1 and
  `bak-hpc1.csub.edu` read healthy archive heartbeats from the deployed image. Cisco1 also
  passed the live Dagster health check against an active direct ODM launcher. The same launcher
  later succeeded. A Cisco1 check used the deployed bridge to read saved state and confirm 108
  terminal Job UIDs. Delivery, capture and active CVAT import still need native checks for this
  hold. See the [alert bridge read](tmp/tasks/dev/cisco1-bridge-read-20261125-LHNtTT/README.md)
  and the
  [scheduled reviewer audit](tmp/tasks/dev/urgent-alert-drift-20261125-ppYbD4/README.md), the
  [live review and node comparison](tmp/tasks/dev/node-review-live-20261125-gzJm3j/README.md),
  [Cisco1 checks](tmp/tasks/dev/cisco1-cvat-review-20261125-fVkvVw/README.md), the
  [active Dagster check](tmp/tasks/dev/cisco1-dagster-review-20261125-z6wQuq/README.md) and the
  [CSU heartbeat check](tmp/tasks/dev/csub-heartbeat-review-20261125-tscxbm/README.md). The
  November 27 standalone CSU bridge check read 70 firing alerts and confirmed 60 Job UIDs. Both
  named replicas answered. The 13:18 UTC fixture missed startup due to CPU capacity. The 19:38
  UTC retry completed on the same node and passed simulated delivery retry and capture.
  Production delivery and capture still need qualification. Review again on December 4. See the
  [native CSU bridge check](tmp/tasks/dev/csub-bridge-1200-3yN7NThI/README.md) and
  [successful fixture and registry review](tmp/tasks/dev/csub-retry-nPJEGi/README.md).

  The 23:02 UTC control captured and encrypted 56 CVAT backend files on Fullerton GPU 06. The
  source mount was read-only and the control made zero object storage writes. Scheduled backup
  and coordinated cloud capture on the node still need qualification. See the
  [CVAT workload and held-node checks](tmp/tasks/dev/held-node-recheck-2259-wuNhL2/README.md).

  The 23:05 UTC coordinated capture failed before its cloud inventory. Fullerton opened TCP
  connections and received the PostgreSQL SSL reply from the service and primary Pod. Both
  connections timed out during TLS negotiation. The last successful backup host passed both
  paths. Keep the hold and trace the Fullerton path with the platform owner. See the
  [paired TLS evidence](tmp/tasks/dev/fullerton-coordinated-capture-2304-XF52Bk/README.md).

  The next paired test passed TLS on both Fullerton paths at an effective TCP MSS of 1,388
  bytes. Both default paths timed out at 1,398 bytes in the last pair. The control host passed
  at its default size. Keep the hold pending a platform trace. See the
  [segment-size evidence](tmp/tasks/dev/fullerton-tls-packet-size-2310-6bUkP6/README.md).

<!-- working-on: Diagnose the recurring InfluxDB standby writer timeouts. -->

- [/] Diagnose the recurring InfluxDB standby writer timeouts. Three retained watchdog failures
  report HTTP 500 write timeouts. The primary logs 279 timeouts. In the worst overlapping
  minute, the standby data disk averaged 36.5 seconds per completed write. On November 25 the
  primary logged ten more timeouts. Four fell in a minute with 4.45-second mean writes. Longer
  disk delays also occurred without logged timeouts. Standby HTTP 500 counters match all ten
  primary timeout logs in six scrape intervals. The first six responses averaged 10.175
  seconds. The later four averaged 20.002 seconds. The live stream returned HTTP 204 at the
  latest check with 7.52 MB queued. Logs and HTTP counters show no new write timeouts from
  21:11 to 23:09 UTC. The standby monitor now exports the single storage-writer timeout counter
  on both replicas and the public endpoint. Compare its next increase with the primary errors
  and standby HTTP responses. Identify the cause before changing standby or replication
  settings. In the next six hours, both replicas kept the writer counter at 1,036 and the HTTP
  500 count at 961. Both database logs had no new timeout entries. Replication returned HTTP
  204 with 8.24 MB queued. The observer captured two new timeouts at 19:13 UTC on November 26.
  The primary logged one replication HTTP 500. The standby recorded one 20-second HTTP 500. Its
  `Date` label can come from the primary replication header, as the pinned parser check
  confirms. The writer counter measures timeouts while waiting for shard writes. The disk
  showed higher write latency in the same window. Both Pods stayed Ready, and replication
  returned HTTP 204. Correlate individual requests and writer stages before changing settings.
  See the
  [new timeout and disk comparison](tmp/tasks/dev/influx-writer-recurrence-1913-20261126-kT3LUG/README.md),
  the [counter follow-up](tmp/tasks/dev/influx-timeout-followup-20261125-ehEdT2/README.md), the
  [writer counter verification](tmp/tasks/dev/influx-writer-stages-20261125-D9GxsN/README.md),
  [standby response comparison](tmp/tasks/dev/influx-replication-target-metrics-20261125-lZvMJ9/README.md),
  [live replication check](tmp/tasks/dev/influx-replication-live-20261125-hYEt4K/README.md),
  [November 25 comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#influx-replication-and-snapshot-timing)
  and the
  [earlier comparison](tmp/tasks/k8s/health-recovery-2026-11-18/resume-2345-20261123-dQQT0n/README.md).
  - At 04:11 UTC on November 27, both replicas recorded eight writer timeouts and four
    20-second HTTP 500 responses. The pinned wrapper can wait on a failed data write and a
    second write to the error bucket before returning one HTTP error. The isolated replay
    verifies that path. The standby disk completed one or two writes during the 04:11 minute,
    and both replicas recorded Ceph slow operations. Replication returned HTTP 204 at recheck.
    The active observer captures writer stacks on the next increase. See the
    [timeout correlation and pinned replay](tmp/tasks/dev/influx-writer-recurrence-0411-20261127-Bmpwxj/README.md).
  - The 21:33 UTC observer captured WAL writes in three profiles. Two showed waits on the WAL
    mutex. Both replicas recorded 21 writer timeouts and 11 HTTP 500 responses across two
    windows. The primary logged 11 replication timeouts. The live stream returned HTTP 204. The
    new observer stays active after a capture. See the
    [writer profiles and disk comparison](tmp/tasks/dev/influx-wal-2133-2322-6AlYH4/README.md).
  - From 00:56 to 00:59 UTC on November 28, both replicas recorded 16 writer timeouts and eight
    HTTP 500 responses. Eleven profiles showed writers waiting on the WAL mutex. The changed
    reverse bridge started after the last timeout. Replication later returned HTTP 204. See the
    [new profiles and disk comparison](tmp/tasks/dev/influx-wal-0056-aob5x3/README.md).
  - [x] Verify InfluxDB recovery after the standby and primary Pod replacements. Both passed a
        direct health check and a live sensor query on their original claims. Primary
        replication returned HTTP 204 with 5,061 bytes queued. Both replicas recorded the
        standby scrape alert. SMTP accepted one failure and one recovery email. The old writer
        observer stopped on its counter reset. A new observer pins the replacement Pod and
        container. See the
        [recovery and observer checks](tmp/tasks/dev/influx-current-replacements-mzWpgRdF/README.md).

- [x] Verify recovery after the November 25 InfluxDB metadata snapshot gap. Both writers'
      schedule timestamps jumped from 12:00 to 14:00 UTC. The late West and Central checks
      found 107- and 108-minute-old backups. Both 19:37 UTC checks verified fresh backups, and
      the main watchdog passed. See the
      [native recovery evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#influx-replication-and-snapshot-timing).

- [/] SKIP: Determine why the Kueue manager probes failed on November 25. The Kueue Deployment
  had zero available replicas from 12:08:30 to 13:48:30 UTC. The two managers recorded 15
  exit-137 restarts near failed liveness probes. All 11,912 Job CREATE errors matched Kueue
  webhook call errors by API server. The CVAT autoscaler, alert-email bridge and InfluxDB
  snapshot schedules recovered. Obtain the Kueue manager logs, kubelet events and webhook
  EndpointSlice history for the two Pod UIDs. The project account cannot read those records.
  See the
  [Kueue and admission timeline](tmp/tasks/dev/admission-webhook-recheck-20261126-wr86sS/README.md)
  and the
  [admission comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#job-admission-during-the-snapshot-gap).
  Both replicas show zero CPU throttling around all 15 restarts. Other Pods continued passing
  probes on both nodes. Confirm the effective manager probes and get the kubelet HTTP results.
  See the
  [restart controls](tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/kueue-pressure.md).

- [/] Qualify the existing Pacific shared-media claim for daily replication. Two West controls
  and two Pacific controls previously failed to mount `ihv-data-cephfs` before code started.
  CSI reports `DeadlineExceeded` and an existing operation after successful attach. The
  November 23 probe confirms the original claim UID and spec. A November 24 read-only probe on
  the node named in the attachment alert reproduced the existing-operation error. Both
  Prometheus replicas previously reported the November 23 attachment as attached without a
  consumer Pod. The November 25 history shows 470 attachment samples, all attached. Both alerts
  fired in the 14:23 Pacific check. Two later failed kube-state-metrics scrapes preceded alert
  resets. Both alerts returned to firing by 19:53 Pacific. The original claims remain Bound and
  attached with no live consumer. Both replicas saw the shared-media attachment present with
  the alert pending at 10:37 UTC on November 26. The pool still had five incomplete placement
  groups and slow metadata warnings. See the
  [latest Pacific comparison](tmp/tasks/dev/east-reader-stage-1035-20261126-enCs4R/README.md).
  Both attachment alerts were firing at 11:25 UTC. Both replicas showed zero mounted-volume
  capacity series for 67 Pacific claims. Three Pacific OSDs report down and out. Their
  `activate` init containers report `CrashLoopBackOff`. Have the storage owner match the
  affected OSDs to the five incomplete groups and check the init logs. See the
  [Pacific OSD evidence](tmp/tasks/dev/urgent-recheck-1126-20261126-JgqNGb/README.md#pacific-cephfs).
  The 13:48 UTC metrics show pool totals. The storage owner still needs the acting OSDs for the
  five incomplete groups. Both attachments remain present. See the
  [Pacific metric checks](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#pacific-cephfs).
  Both replicas saw the same five incomplete groups and three OSDs down and out in all returned
  samples from November 19 at 18:05 UTC through November 26 at 20:00 UTC. The three `activate`
  containers report errors and 2,355, 6,191, and 13,201 restarts. See the
  [Pacific OSD and pool timeline](tmp/tasks/dev/pacific-osd-timeline-20261126-fIdPUp/README.md).
  The two attachment nodes and their CephFS CSI Pods report Ready. Have the storage owner
  inspect the captured CSI Pod identities, mount attempt, and Pacific pool. CSI Pod logs and
  direct attachment and Ceph filesystem reads require platform access. Preserve the original
  claim and qualify its mount and in-place copy before activation. Both replicas still saw five
  incomplete groups and two firing attachment alerts at 23:02 UTC. Both original claims
  remained Bound. See the
  [23:02 Pacific recheck](tmp/tasks/dev/regional-audit-2302-20261126-xomKLj/README.md) and the
  [attachment alert reset](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/pacific-alert-reset.md),
  [CSI node and attachment check](tmp/tasks/dev/pacific-csi-node-health-20261125-ZEA4ud/README.md),
  the [mount control check](tmp/tasks/dev/pacific-mount-inventory-20261125-FKIes4/README.md),
  the [attachment and pool comparison](tmp/tasks/dev/pacific-csi-20261125-EJZJOO/README.md),
  the
  [latest raw read](tmp/tasks/dev/urgent-runtime-20261125-bVpHGD/README.md#waits-and-holds),
  the
  [attachment evidence](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#pacific-attachment)
  and the
  [native evidence](tmp/tasks/k8s/health-recovery-20261124-VuUXMx/README.md#shared-media). At
  02:40 UTC both replicas still saw five incomplete groups. The provisioner logged 2,547
  failures for an old replacement claim that the native API could no longer find. Both replicas
  still saw the original volume and attachment. The storage owner can trace the old operation
  by its UID. See the
  [exact claims and CSI events](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md#pacific-storage).

  At 15:55 UTC both replicas missed the current attachment samples while the exporter was down.
  All 57 earlier samples still showed both attachments. Both claims remained Bound. The pool
  still had five incomplete groups. Keep the schedule suspended. See the
  [scrape and claim checks](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/pacific-recheck.md).

  At 21:29 UTC two native Jobs mounted the original claim read-only. The second found
  `IHV_UPLOAD` and no `IHV` or `.ihv-mirror`. Both replicas still reported five incomplete
  groups. A read-only inventory mounted West and Pacific and started the capacity comparison.
  Verify its transfer estimate and reserve before seeding. Keep Pacific suspended until a
  complete seed and independent readback pass. See the
  [mount and inventory checks](tmp/tasks/dev/pacific-reattach-2128-vJ7aSP/README.md). Two
  additional West hosts passed read-only mounts of both claims. The published mirror image and
  original claim UIDs are pinned in the seed plan. Server dry runs admitted the writer and both
  indexed reader Jobs at one CPU and 2 GiB requested per Pod. Check the completed capacity
  receipt before creating the seed. See the
  [seed plan and admission](tmp/tasks/dev/pacific-seed-plan-2206-axlFhH/README.md).

  A handoff watches the original inventory Job. After it passes the 256 GiB reserve check, the
  handoff verifies the claim identities and runs a fresh admission check before creating the
  pinned writer. Start the reader Jobs after the writer publishes its checksum assignments. See
  the [writer handoff and tests](tmp/tasks/dev/pacific-seed-handoff-2223-tgHawF/README.md).

  Extend the original inventory deadline to four hours. Both observers follow the same Job. See
  the
  [deadline and handoff checks](tmp/tasks/dev/pacific-inventory-deadline-2234-rUI75X/README.md).

  The checksum reader handoff waits for all five assignments and the same running writer
  container. Keep the schedule suspended until the seed and destination-only readback pass. See
  the [reader handoff and tests](tmp/tasks/dev/pacific-reader-handoff-2240-hfvKXG/README.md).

  The independent readback observer waits for the writer and both checksum Jobs to complete. It
  checks the exact receipt from the original Pacific claim on a separate host. See the
  [destination-only readback handoff](tmp/tasks/dev/pacific-readback-handoff-2247-hsHywr/README.md).

- [x] Recheck the historical Timescale range read against its five-second SQL deadline. On
      November 24 the read returned 3,837 rows in 6.3 milliseconds through the primary-key
      index. All 12 exact-key checks passed. If the original timeout recurs, capture the exact
      SQL before choosing a query or index change. See the
      [read comparison](tmp/tasks/dev/wait-skip-review-20261124-2I2uxF/timescale-range.json).

<!-- working-on: Qualify consistent alert state across both public Prometheus replicas. -->

- [/] Qualify consistent alert state across both public Prometheus replicas. The email bridge
  now reads both named replicas and combines firing alerts by logical identity. Recovery
  requires readable rule state from both replicas. From 16:33 to 16:43 UTC, the public route
  and both named replicas agreed at all 21 sample times. The project account cannot patch the
  shared rules. See the
  [current three-route comparison](tmp/tasks/dev/continued-waits-1643-igcjLfYc/compared-live-range.json).
  An earlier public Thanos window failed consistency checks. Shared monitoring workload reads
  and deployment writes remain denied. The November 22 named-replica check found four
  `KubeJobFailed` identities seen on only one replica. Repair the shared service through its
  monitoring owner. The November 24 fixed-time check matched 133 identities across both
  replicas and the public endpoint. The November 23 check passed 16 of 21 samples. Five sample
  sets had a timeout. On November 25 both named replicas answered but disagreed on one Splat
  failure alert in two samples. Their last failure samples were 34 seconds apart. The latest
  completed window matched 20 of 21 samples. The 13:21 Pacific Central backup success appeared
  135 seconds apart in a fixed range query. The five missing evaluations on replica 0 match
  five failed kube-state-metrics scrape samples. Across six hours, 19 successful scrapes took
  more than the 60-second interval. A 119.747-second scrape preceded a 121.493-second gap near
  the 17:21 Pacific backup. Replica 0 peaked at 132.440 seconds. The 14:21 Pacific backup
  appeared 15 seconds apart. The CVAT recovery trace links a 30-second alert clear difference
  to scrape completion across two rule evaluations. A replay still shows a public instant and
  range difference. Both CVAT alerts have one SMTP acceptance each for failure and recovery.
  The 15:21 Pacific backup exposed another public freshness change. Public runtime fingerprints
  and raw metric samples match both named Prometheus servers across requests. Each sampled
  response comes from one replica, even when the request sets `dedup`. The two longest scrapes
  in the November 26 window lasted 124 and 131 seconds. The exporter samples point to time
  outside the measured HTTP handler. Ask the monitoring owner to compare per-request proxy,
  transfer and sample append timings and confirm the public route. At 13:32 UTC both main
  scrapes reported a TCP reset. Kubernetes recorded an OOM kill for the main proxy, which has a
  40 MiB limit and now reports 60 restarts. The extended history matches all eight paired
  failures with proxy OOM kills. Each failed container recorded a lifetime memory maximum
  between 41.16 and 42.86 MiB. The exact image passed two overlapping synthetic scrapes under
  40 MiB. Both replicas kept the CPU warning active during the live gap. The monitoring owner
  still needs logs from the proxy and kubelet to qualify a resource repair. Preserve routing
  and notification state. See the
  [deployment identity and eight failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md),
  [production memory and failure comparison](tmp/tasks/dev/ksm-production-memory-1400-20261126-aZvi3W/README.md),
  [isolated proxy memory test](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#main-kube-state-metrics-proxy),
  [matched OOM events and live alert check](tmp/tasks/dev/ksm-cpu-gaps-1330-20261126-shYKPb/README.md),
  [exporter timing comparison](tmp/tasks/dev/ksm-scrape-stage-1026-20261126-yJRoJC/README.md),
  the
  [scrape duration and gap comparison](tmp/tasks/dev/central-scrape-0121-20261125-DLcHf8/README.md),
  the
  [public replica routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md),
  the [CVAT recovery trace](tmp/tasks/dev/cvat-replica-recovery-20261125-w9tmG4/README.md), the
  [14:21 replica comparison](tmp/tasks/dev/central-audit-followup-20261125-a4hqOt/prometheus-trace-comparison.json),
  the
  [Central backup scrape trace](tmp/tasks/dev/central-freshness-replicas-20261125-YEvtJ7/README.md),
  [replica timing](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#prometheus-replicas),
  the [fixed-time check](tmp/tasks/dev/urgent-followup-20261124-eptj7m/replica-single.json) and
  the
  [21-sample check](tmp/tasks/k8s/health-recovery-2026-11-18/followup-delivery-20261123-D3Z7vp/replicas-5OUSsQ/README.md).
  - Four proxy OOM kills between 21:24 and 21:36 UTC interrupted both replicas. All recorded
    RAM ratios for four ThingsBoard database Pods stayed below 20 percent. Both replicas reset
    their pending timers four times and last restarted them at 21:38:07 UTC. Both Pacific
    attachment alerts also reset. See the
    [first two failures](tmp/tasks/dev/memory-underuse-2131-20261126-EMhTK2/README.md) and the
    [later failures](tmp/tasks/dev/memory-gap-watch-2305-20261126-HrrjiL/README.md).
  - The maintained rules reproduced a pending memory timer reset during exporter recovery. A
    local guard passed 13 cases and the existing behavior tests. It requires fresh memory for
    every expected container under the same Pod UID. A bounded observer checked both replicas
    every 15 seconds. Five live reads failed on replica 0. Retained samples show that both
    replicas kept all four timers at those timestamps. The 30-minute capture observed no new
    recording gap. Both replicas kept the same four pending timers. Two local Prometheus
    processes then reproduced the reset and verified the candidate through exporter recovery
    with a shorter timer. See the
    [live gap capture](tmp/tasks/dev/memory-triggered-2350-20261126-vj7l2T/README.md), the
    [local Prometheus recovery test](tmp/tasks/dev/memory-native-replay-2340-20261126-XdmhhM/README.md),
    [completed observation window](tmp/tasks/dev/urgent-2335-20261126-xphKK9/README.md#prometheus-observer),
    [missed read comparison](tmp/tasks/dev/central-audit-2321-20261126-NNVEWj/README.md#observer-reads),
    [full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) and the
    [retained gap inputs](tmp/tasks/dev/memory-pending-2250-20261126-Q6rF5O/README.md).
  - [x] Keep pending memory warnings through a brief main exporter outage. Two natural proxy
        OOM kills reset four timers on both replicas. The reviewed rule recovered all 44
        missing Pod evaluations in read-only replays. Both replicas loaded it by 04:00 UTC and
        kept all four current timers. Both reviews and the full gate passed. See the
        [gap, replay, and live rollout](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/README.md).
  - [x] Verify warning continuity through the next natural exporter outage with the revised
        rule loaded. The 04:39:19 UTC proxy OOM kill interrupted both replicas. The fallback
        covered all 20 missing Pod evaluations and preserved all four timer start times through
        recovery. Keep full replica restarts and the proxy OOM investigation open. See the
        [first natural gap after rollout](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/README.md#first-natural-exporter-gap).
  - [x] Use the last complete container set for each memory warning. A confirmed init sidecar
        stop no longer leaves an old sidecar in the fallback set. Both reviews and the full
        gate passed. Both replicas loaded the rule and kept all four original warning timers.
        See the
        [membership replay and live rollout](tmp/tasks/dev/memory-snapshot-membership-0506-VzjnXmGU/README.md).
  - [x] Verify the new membership rule through a natural exporter outage. The 09:43:16 UTC
        proxy OOM kill interrupted both replicas. The fallback covered all 24 missing
        evaluations. Both replicas kept all four warning timers at 03:48:07 UTC, and all four
        warnings fired at 09:48:07 UTC. SMTP accepted one email per warning. Keep the full
        replica restart and exporter OOM reviews open. See the
        [complete gap and timer check](tmp/tasks/dev/memory-membership-followup-fd5ZBe2M/README.md).
  - [x] Audit the four ThingsBoard memory warnings against their database roles. All four
        warned Pods were streaming replicas. The same CloudNativePG resource template also
        covers the primary, which reached 12.46 GiB of total memory in three days of samples.
        Both regional TimescaleDB replicas have 3,276 MB of shared buffers. Qualify startup and
        WAL replay before reducing those budgets. See the
        [native memory and database checks](tmp/tasks/dev/thingsboard-memory-warning-S5AIKhoj/README.md).
  - During replica 1 recovery, all four memory warning timers restarted at 02:27:07 UTC.
    Replica 0 kept 21:38:07 UTC. Replica 1 had raw memory before the recorded ratios. Its
    19-minute sample gap exceeds the proposed two-minute snapshot. A separate local startup
    test restored the old timer with an available ratio and reset it when the ratio arrived
    late. Keep the full replica restart distinct from a short exporter gap. See the
    [startup and timer comparison](tmp/tasks/dev/priority-waits-0225-20261127-sjNxJ6/memory-restart.md).
  - Both Pacific attachment alerts returned to firing on replica 1 at 02:42:22 UTC. Replica 0
    kept both firing across the restart. Neither delivery history contains a matching notice
    since 02:00 UTC. Both replicas still report five incomplete placement groups and no mounted
    volume sample for either original claim. See the
    [attachment and notification comparison](tmp/tasks/dev/pacific-alert-restart-0325-20261127-hDZ2bn/README.md).
  - After the later exporter OOM kills, both Pacific attachment alerts returned to firing on
    both replicas by 04:03:22 UTC. Both delivery histories recorded zero new notices. The
    original attachments remained present and no project Pod used either claim. See the
    [exporter-gap and delivery checks](tmp/tasks/dev/memory-warm-0328-20261127-I8t24K/pacific-attachment-recurrence.md).
  - Replica 1 failed DNS from two nodes after replica 0 recovered. Both named replicas passed
    readiness and query checks at 07:56 UTC. The 07:57 UTC bridge Job reconciled 95 firing
    alert series. The bridge cleared its saved outage state. See the
    [replica 1 outage evidence](tmp/tasks/dev/urgent-followup-0645-20261125-fgnZzr/README.md#prometheus-and-alert-bridge)
    and the
    [scheduled reconciliation](tmp/tasks/dev/urgent-followup-0645-20261125-fgnZzr/bridge-after-replica-recovery.json).
  - The replica 1 worker rebooted at 06:52 UTC and returned to Ready. Replica 1 was still
    unavailable. The archive records one accepted outage email. All 106 terminal Job alerts on
    replica 0 match native failures and saved acknowledgments. See the
    [outage delivery audit](tmp/tasks/dev/alert-outage-impact-0651-20261125-r0biub/README.md).
  - Four more retired Splat Job alerts cleared by 01:15:26 UTC. Both replicas and the public
    endpoint agree. Kubernetes still has no Job under those names. All four have seven-day TTLs
    in the private archives, and the delivery audit found no new notices. See the
    [retirement and delivery checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/retired-alerts/README.md).
  - Seven retired Splat Job alerts cleared across both replicas and the public endpoint by
    08:53 UTC. The saved failure acknowledgments remain. The delivery archive records no new
    notices for those UIDs. See the
    [expiry and delivery checks](tmp/tasks/dev/terminal-retired-check-0826-20261126-PqN0mb/README.md).
  - Three retired Central prefetch Jobs each have one accepted failure email and no recovery
    email. Each UID has three capture folders from before the 08:45 UTC rollout. All three
    alerts cleared by 16:50 UTC on both named replicas and the public endpoint. The bridge kept
    the three failure acknowledgments and created no further deliveries or captures. See the
    [exact UID, delivery, and archive checks](tmp/tasks/dev/prefetch-retirement-1643-20261126-8IbydM/README.md).
  - The 08:52 UTC 21-sample check matched 18 samples. The differences came from one retired
    Splat alert and two near-deadline warnings. The scrape timing shows why the CVAT and
    PurpleAir warnings cleared on different rule evaluations. See the
    [replica timing evidence](tmp/tasks/dev/replica-window-0852-20261126-wh4SJA/README.md).
  - The 16:54 to 17:04 UTC window matched 20 of 21 samples. The sole difference came from a
    real CPU drop in West checksum reader 0. Both replicas cleared its alert after their
    recovery period, 30 seconds apart. The bridge recorded one accepted recovery. See the
    [CPU and delivery comparison](tmp/tasks/dev/active-waits-1656-20261126-DgOcXO/replica-analysis.md).

<!-- working-on: Qualify retained Job logs and unpublished checkpoints before further cleanup. -->

- [/] Qualify retained Job logs and unpublished checkpoints before further cleanup. All 31
  encrypted Pod archives match their recorded hashes. Nine checkpoints have verified private
  exact versions. The private archive preserves 120 persisted logs. All 14 Pods tied to missing
  execution streams are absent. West S3 has five Pod records with one matching UID. The West
  version scan checked all 14 Pod names and 414 metadata versions. The ten candidate log
  versions contain two distinct runtime diagnostics. Continue from an archive with the original
  Pod UIDs and execution streams. A separate West reader verified three other absent Splat Job
  UIDs and their three saved execution logs. Another reader verified seven more Job UIDs and
  found execution logs for five. Historical metrics identify the other two Pod UIDs. Their
  exact West version listings contain no execution logs. Central and East S3 each completed
  exact-prefix version checks for all 16 Pod UIDs and found no matching archive metadata or
  execution streams. Ten local encrypted archives match their export hashes. Their receipts
  show no available native log in 20 requested streams. Dagster's worker-start event ties one
  missing Pod's Job to its step. An exact S3 version holds 3,133 bytes of that step's stderr.
  Three more prefetch Pod UIDs have no log match in the West, Central, or East version
  listings. Both replicas saw two containers waiting. One replica saw the third container
  running before the Job reached terminal failure. Keep that execution stream and the original
  16 open for an archive with the original UIDs. The retired Splat check found four execution
  streams and three gaps. The two known Pod UIDs had no regional log match. The Central stage
  Job's archived event identifies a Pod name. The first namespace monitoring sample available
  in the latest check comes more than three hours after the failure. Obtain a retained native
  Pod record or execution log for the original UID. The November 27 17:17 UTC audit verified 28
  private captures for 12 retired Jobs. Five have execution logs. Thanos recovered all seven
  other Pod identities and recorded two OOM kills and two errors. Exact-version searches across
  all three regions found no execution streams for those seven. Preserve the records, claims
  and data. Every retained sample for three of the seven Pods showed Pending and unscheduled.
  Their last samples fell 8 to 33 seconds before the Job deadlines. Reopen the log search for
  those three if new records show a scheduled attempt. Continue the log search for the other
  four. See the
  [historical scheduling evidence](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/retired-deadlines.md),
  [17:17 UTC archive and historical checks](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/README.md),
  the
  [two newly retired Job captures and historical Pod UIDs](tmp/tasks/dev/terminal-audit-0430-20261127-bs0dMW/README.md),
  [monitoring coverage and archive checks](tmp/tasks/dev/stage-pod-uid-2125-20261126-v9RmnN/README.md),
  [retired Splat Job archives](tmp/tasks/dev/retired-splat-2003-20261126-YSEAzd/README.md),
  [three prefetch Pod checks](tmp/tasks/dev/prefetch-retirement-1643-20261126-8IbydM/README.md),
  [Dagster log and local archive checks](tmp/tasks/dev/queue-recheck-1134-20261126-4ID8yI/README.md),
  [regional version checks](tmp/tasks/dev/retained-log-regions-0926-20261126-9d4112mj/README.md),
  [seven Job captures](tmp/tasks/dev/terminal-retired-check-0826-20261126-PqN0mb/README.md),
  [three Splat captures](tmp/tasks/dev/removed-splat-capture-0718-20261125-plx7mg/README.md),
  the
  [retained version check](tmp/tasks/dev/retained-log-version-audit-20261125-tiD8cZ/README.md),
  [exact-version search](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#retained-execution-logs)
  and the
  [log retention check](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/recheck-20261122-fMUHFG/README.md).

<!-- working-on: Verify Splat GPU recovery before clearing its placement hold. -->

- [/] Verify Splat GPU recovery before clearing its placement hold. The November 25 smoke on
  `ry-gpu-08.sdsc.optiputer.net` reached the four-minute deadline during the 9.78 GB image
  pull. After a CPU-only warm-up, the pinned trainer passed CUDA on one RTX 3090. DCGM still
  reported Xid 79 for GPU 4. The 13:14 Pacific read shows Xid zero on eight devices, including
  the matching UUIDs for GPUs 4 and 6. Ten-minute samples peaked at 100% utilization on both
  devices. The NVLink bandwidth samples remained zero. Active Pods request all eight GPUs. On
  November 26 replica 0 recorded 52 Xid 79 samples for GPU 4 from 07:00 to 07:31 UTC.
  `GPUFailed` and `NVRMRPCFailed` were true in the same window. Replica 1 had no matching
  coverage then. Both replicas recorded another Xid 79 interval on the same GPU 4 from 18:03 to
  18:10 UTC on November 26. Both fault conditions persisted through 18:15 UTC. Current samples
  show Ready and Xid zero. Keep the hold. Require a platform review and native checks of both
  affected GPUs and their NVLink topology before release. Direct node access remains
  unavailable. See the
  [recurring GPU fault](tmp/tasks/dev/splat-gpu-recurrence-0408-20261127-eZNLu8/README.md),
  [November 26 fault window and live hold](tmp/tasks/dev/regional-audit-1737-20261126-G8OyK3/splat-gpu.md),
  [current device comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-current-xid-comparison.json),
  [GPU activity](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-recent-gpu-util.json),
  [NVLink samples](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-recent-nvlink.json),
  [GPU requests](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-requested-current.json),
  [GPU smoke evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-gpu-smoke)
  and
  [native review](tmp/tasks/k8s/health-recovery-2026-11-18/resume-2345-20261123-dQQT0n/README.md).

- [x] Confirm the Central alert-audit backup still excludes `gp-argo.usd.edu`. Node runtime
      qualification belongs to cluster support. Preserve the exclusion and its review date. See
      the
      [tenant scope decision](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md#tenant-scope-and-support-escalation)
      and
      [live CronJob readback](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/central-audit-cron-gate.json).

- [/] SKIP: Central deployment identity and escaped stored-value access remain unavailable.
  Match the actual backend, database and parser before activating the prepared CSV adapter. The
  pinned-source candidate passes all 54 upstream and regression tests plus the full race run. A
  native nine-value Flux fixture preserves string bytes, native types, metadata and nanosecond
  timestamps through the real Go client. Require exact central source-record comparisons and
  deployed readback. Preserve source text and local values. See the
  [adapter qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md).

- [/] SKIP: The goals-stream cutoff needs service-side route and backend evidence. Independent
  H02A and workstation clients receive HTTP 200 and 882 bytes, then fail about 60 seconds after
  headers on both HTTP/1.1 and HTTP/2. HTTP/2 reports INTERNAL_ERROR. Changing protocol or user
  agent does not fix the reproduced failure. A shared service idle cutoff is a candidate, but
  the deployed proxy and backend remain unidentified. Inspect effective timeouts and correlate
  service logs before selecting a repair. Preserve local deadlines, retry behavior, rules and
  the qualified image. Require a sustained idle stream and actual subsequent goal delivery
  after repair. See the
  [protocol and client controls](tmp/tasks/dev/scheduler-http2-2026-11-16/README.md).

- [x] Reconcile the November 16 Pacific ODM scratch attachment alert and verify the retained
      claim. A November 27 Job mounted the original claim read-only, counted 48 root
      directories and read one complete historical log. Both monitoring replicas confirmed the
      attachment alert cleared. Keep the claim and its historical data under the recovery hold.
      See the
      [mount and alert verification](tmp/tasks/dev/pacific-scratch-readonly-2136-ibutco/README.md).

### Maintenance

## Deferred

- [ ] Test a read-only bridge from the Govee account to IHV MQTT for the H5901 timer and H5044
      gateway. Check which events the timer exposes through the
      [Govee MQTT event API](https://developer.govee.com/reference/subscribe-device-event). If
      watering events are missing, check the account stream from the
      [H5901 hardware test](https://github.com/lasswellt/govee-homeassistant/issues/135). Run a
      short watering cycle from the app. Compare valve open and close timestamps and any
      reported water volume with the app history. Publish verified fields on a dedicated IHV
      MQTT topic.

- [ ] Add soil probe depth history to the
      [PostGIS sensor catalog](map/SCHEMA.md#sensor-record). Key depth by DevEUI and probe
      channel, with a stable key for single probes. Add an assigned depth of 18 in (45.72 cm)
      to each probe's historical deployment. At deployment or redeployment, record the new
      depth and the actual UTC timestamp. Use the prior depth before that timestamp and the new
      depth from that timestamp onward. Prevent overlapping depth periods. Expose `depth_cm`
      through the public API and [export scripts](sensors/sensor-exports/README.md). Join each
      reading by its observation time. Test both sides of a redeployment and the exact
      transition time.

- [ ] Recheck the retained script ConfigMaps after rollback revisions and held workloads
      retire. Keep the CVAT and runner rollback sources, TimescaleDB handoffs, and suspended
      ODM activation. Nautilus denies direct deletion of the inactive PostGIS revision and nine
      resource lists remain unreadable. The November 26 scan found no active script mounts in
      the readable workloads. The corrected scan found the legacy node-review script ConfigMap
      in `nrp-thingsboard` with no readable references. The live CronJob uses its data-only
      replacement. Complete the Argo and PodTemplate reference check before cleanup. The
      rollback revisions and held workloads still exist. See the
      [corrected namespace and reference check](tmp/tasks/dev/active-waits-1656-20261126-DgOcXO/README.md),
      [November 26 comparison](tmp/tasks/dev/configmap-recheck-1114-20261126-5yO8jo/README.md)
      and the
      [migration checks](tmp/tasks/k8s/image-owned-remaining-20261119/active-closeout-dx3EQn/README.md).
      The November 27 recheck included binary ConfigMap keys and ephemeral containers. It found
      zero active script mounts in readable lists. Helm rollback records and held workload
      references remain. The project account cannot list namespaced or cluster-wide Argo
      templates or PodTemplates for the node-review cleanup. See the
      [current references and access checks](tmp/tasks/dev/configmap-waits-1457-QIIh9xke/README.md).

- [/] SKIP: Wait for a separately approved 2026 direct ODM recovery journal. The live queue
  contains only the completed September 25 journal. Its four plan hashes match, and all four
  public rasters and both index tiles per area pass readback. Keep the December 2025 H4 work
  deferred under its [Map task](map/TODO.md). Preserve the historical approval and snapshot.
  Qualify new recovery plans for native bytes, geometry, coverage and exclusive publication.
  See the [maintained recovery owner](ingestion/README.md#publish-verified-recovery-cogs) and
  [live queue and tile checks](tmp/tasks/dev/recovery-journal-audit-1340-20261126-RVK5LF/README.md).
