# IHV - TODO Tasklist

## Pending

### Urgent

<!-- working-on: Restore reliable alert delivery and recover the November 18 failed scheduled work. -->

- [/] Restore reliable alert delivery and recover the November 18 failed scheduled work. Stop
  repeated false transitions without losing real failures or notification state. Qualify
  consistent Prometheus reads, Central backups, East artifact copy, reference ingestion and the
  East shared-media seed. Central backups, the East artifact copy and reference ingestion pass
  native verification for the original failures. The later Central artifact copy also passed
  independent readback. The East shared-media seed and five checksum Pods finished. Its
  destination-only readback is running. The alert bridge now uses 256 MiB after three recent
  OOM kills. The next three scheduled Jobs passed. The November 24 audit found 159 SMTP
  acceptances. Each of the 20 terminal Job UIDs received one alert. The Mac monitor sent eight
  bridge freshness failure and recovery pairs. Two retained bridge Pods logged diagnostic
  capture timeouts during the last failure period. The latest bridge run passed and the capture
  queue was empty. The packaged collector now reports the last known stage after a timeout.
  GitLab job 198644 published the image. The published image passed a Kubernetes smoke test at
  the existing 45-second deadline. The live bridge and its manifest use the new digest. The
  21:40 Pacific scheduled Job completed on that digest and reconciled 135 firing alert series.
  The November 25 audit matched all 109 firing Job alerts to native failures, saved
  acknowledgments, capture receipts and one SMTP acceptance each. All 160 saved UID
  acknowledgments match that audit snapshot. The 15:57 Pacific comparison added one Splat
  preflight failure. Its UID has one acknowledgment, one capture receipt and one SMTP
  acceptance. A corrected fixture passed on the same image. Shared Prometheus repair and the
  East readback remain open. Preserve failed evidence, stored versions and storage holds. See
  the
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
  - [x] Reset the memory underutilization timer when a replacement Pod takes the same name. The
        regression reproduced the stale timer. Both replicas replayed the new rule at the East
        and Pacific replacements. The full gate passed. All three monitoring routes loaded the
        new rule. Both audit copies found zero new accepted notifications for the four checked
        warnings. See the
        [timer and rollout checks](tmp/tasks/dev/tb-database-sizing-20261129-noxSrr4K/timer.md).
  - [/] Verify the inherited Pacific memory warning after the replacement has its own six-hour
    window. Replica 1 still reports the old timer after the rule update. Compare both replicas
    near 04:38 UTC on November 30 and check both audit copies for duplicate delivery.
  - [x] Preserve memory warning timers at the exact two-minute snapshot cutoff. A late exporter
        scrape had reset four timers on one replica. The rule now includes the sample at
        exactly two minutes. The replay passed at the cutoff, after data resumed, and when the
        gap exceeded the cutoff. Both replicas kept all four timers through two live
        evaluations after rollout. The public route matched the updated expressions. The
        delivery audit found zero new rows for the four identities. See the
        [trace, regression, and live rollout](tmp/tasks/dev/memory-snapshot-boundary-20261129-xFFmy8da/README.md).
  - [x] Match four more proxy OOM kills to both monitoring replicas on November 29. Each kill
        interrupted both scrapes. Replica 1 reset four timers after the final kill. The
        boundary fix later held all four timers on both replicas through 120 successful scrapes
        each. Both audit databases found zero accepted standby memory warnings in the incident
        or post-rollout windows. See the
        [scrape and delivery comparison](tmp/tasks/dev/ksm-proxy-1556-20261129-SZtSSc/README.md).
  - [x] Trace the November 29 17:24 UTC metrics proxy OOM kill. Both replicas reset all 72
        shared Job-failure timers. All 35 IHV terminal Job alerts kept their timers and one
        prior SMTP acceptance each. The audit found zero new acceptances. See the
        [timer and delivery checks](tmp/tasks/dev/shared-job-timer-20261129-h8eASqyW/README.md).
  - [x] Audit all firing shared Job failures at 21:48 UTC. All three routes matched 72 native
        failed Job UIDs. The 35 IHV terminal alerts point to the same UIDs in the shared set.
        Both audit databases record one SMTP acceptance per IHV UID and zero for the shared
        alert names. See the
        [native Job and email audit](tmp/tasks/dev/native-job-alert-audit-2148-20261129-Jm4ioipB/README.md).
  - [x] Verify standby memory warning delivery during the replica timer split. Replica 0 kept
        four warnings firing. Replica 1 still had four pending from the 13:13 UTC reset. The
        bridge kept all four records failing, and both audit databases found zero new SMTP
        acceptances for them. At 19:13:56 UTC both replicas and the public route reported all
        four warnings firing. Both audit databases confirmed zero new acceptances at 19:16 UTC.
        See the
        [replica and delivery checks](tmp/tasks/dev/standby-warning-gap-1653-20261129-myOjhU/README.md).
  - [x] Check near-simultaneous scrapes on the pinned metrics proxy image. Both HTTPS responses
        passed at 40 MiB and 64 MiB. The clients started about 1.19 seconds apart and matched
        all 2,968,621 samples per response. The production allocation at failure still needs
        monitoring logs. See the
        [isolated proxy checks](tmp/tasks/dev/ksm-aligned-scrapes-20261129-CDPk6S/README.md).
  - [x] Deploy the Kafka memory warning correction. Both named replicas and the public route
        verified the updated warning and both ratios for all three brokers. The replay put 438
        of 441 old warning samples below 70% on each replica. The warning keeps its original
        signal when cache evidence is incomplete. See the
        [replay and live rule checks](tmp/tasks/dev/kafka-cache-warning-20261129-0t0FLi8L/README.md).
  - [x] Check live CPU throttling on the GitLab runner and TimescaleDB readiness sidecar. Both
        averaged under eight millicores against requests of 100 millicores. Both replicas saw
        both Pods Ready across two hours and 1,440 SQL readiness checks with zero failures. See
        the
        [resource and readiness checks](tmp/tasks/dev/cpu-throttling-2137-20261129-mfb7nykr/README.md).
  - [x] Compare the East audit replica-lag alerts with the primary's replay metrics. Both
        replicas found four firing periods. The primary showed zero replay bytes and seconds at
        the matching sample times. Native SQL confirmed streaming and zero byte lag at 09:46
        UTC. See the
        [exporter and database comparison](tmp/tasks/dev/east-audit-lag-0943-20261129-aQULLk9o/README.md).
  - [x] Qualify and deploy the East audit replica-lag warning. The primary now reports replay
        backlog for a streaming client with a known position. The rule checks the exact mirror
        and keeps the lag condition when evidence is missing. Both replicas and the public
        route verified the alert and its recordings. See the
        [rollout and replay checks](tmp/tasks/dev/east-audit-lag-rule-20261129-OPQ2Ymku/README.md).
  - [x] Check missing audit lag metrics when two Pods overlap in one region. The live rule
        matches each mirror to its own lag metric. Tests verify missing and stale data in both
        directions and one regional identity for multiple missing metrics. Both replicas and
        the public route evaluated the revised condition. See the
        [overlap replay and rollout](tmp/tasks/dev/audit-lag-overlap-20261129-PBua953D/README.md).
  - [x] Audit terminal Job alert delivery on November 29 at 05:39 UTC. Both named replicas and
        the public route agreed on 35 firing alerts. All 35 matched native Job UIDs, one
        acknowledgment, one SMTP acceptance and one capture receipt each. The nine-day audit
        found zero duplicate failures across 70 terminal UIDs. See the
        [alert and delivery audit](tmp/tasks/dev/terminal-delivery-0540-20261129-0J5MxlxK/README.md).
  - [x] Reconcile terminal alerts after the 10:30 UTC PurpleAir retry. All 35 firing alerts
        matched one native failed Job UID, one saved acknowledgment, one capture receipt, and
        one SMTP acceptance each. The completed PurpleAir Job produced zero terminal alerts.
        Its reading matched InfluxDB and both ThingsBoard copies. See the
        [delivery reconciliation and readback](tmp/tasks/dev/alert-delivery-1031-20261129-JVCJiJyW/README.md).
  - [x] Audit terminal Job alert delivery after the November 29 memory rule rollout. All three
        routes agreed on 35 firing alerts. Each matched a native failed Job UID, a saved
        acknowledgment, a capture receipt, and one SMTP acceptance. The nine-day audit found no
        duplicates across 65 terminal Job UIDs. See the
        [current reconciliation](tmp/tasks/dev/terminal-delivery-1400-20261129-U84zDYMx/README.md).
  - [x] Verify terminal Job delivery against both audit database copies at 15:14 UTC. All three
        monitoring routes matched 35 failed Job UIDs. Each had one acknowledgment, one capture
        receipt, and one SMTP acceptance. The audit databases matched all 65 terminal UIDs in
        the nine-day window with zero duplicates. See the
        [regional delivery comparison](tmp/tasks/dev/terminal-delivery-1513-20261129-7qBz5h/README.md).
  - [x] Verify the November 29 14:00 UTC West and Central InfluxDB metadata snapshots. Both
        writers completed. The 14:07 scheduled readers opened the exact snapshots from
        read-only destination claims. Both verified the Bolt files with zero problems. See the
        [scheduled writers and readback](tmp/tasks/dev/influx-metadata-1400-20261129-nfJh762M/README.md).
  - [x] Verify the November 29 15:00 UTC West and Central InfluxDB metadata snapshots. Both
        writers completed. The 15:07 scheduled readers opened the exact writer snapshots from
        read-only destination claims and reported zero problems. See the
        [scheduled writers and readback](tmp/tasks/dev/influx-metadata-1500-20261129-zlk9aJ/README.md).
  - [x] Verify the November 29 16:00 UTC West and Central InfluxDB metadata snapshots. Both
        16:07 scheduled readers verified the exact writer snapshots on read-only claims. They
        reported zero problems. All three monitoring routes matched the four native success
        times. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-1600-20261129-xV3Oxp/README.md).
  - [x] Verify the November 29 17:00 UTC West and Central InfluxDB metadata snapshots. Both
        17:07 scheduled readers verified their exact writer snapshots with zero problems. All
        three monitoring routes matched the native completion times on recheck. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-1700-20261129-tcYtr3/README.md).
  - [x] Verify the November 29 17:30 UTC West and Central InfluxDB metadata snapshots. Both
        scheduled readers verified their exact snapshots with zero problems. Both named
        replicas and the public route matched all four native completion times. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-1730-20261129-ooYg9O/README.md).
  - [x] Verify the 18:00 and 19:00 UTC West and Central InfluxDB metadata snapshots. Four
        scheduled readers opened the exact snapshots and reported zero problems. Both named
        replicas and the public route matched all eight native completion times. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-1900-20261129/README.md).
  - [x] Verify the 20:00 UTC West and Central InfluxDB metadata snapshots. Both scheduled
        readers checked the exact snapshots with zero problems. By 20:09:05 UTC both monitoring
        replicas and the public route matched all four native completion times. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-2000-20261129-ppvysIKI/README.md).
  - [x] Verify the 21:30 UTC West and Central InfluxDB metadata snapshots. Both scheduled
        readers verified the exact snapshots with zero problems. The three monitoring routes
        matched all four native completion times at 21:40 UTC. See the
        [writer and readback checks](tmp/tasks/dev/influx-metadata-2115-2130-20261129-bxDnBf57/README.md).
  - [x] Verify recovery of the November 29 08:01 UTC email-bridge failure. The original Pod
        stayed in initialization through the deadline. Its runtime reported sandbox and
        teardown errors. The Pod cleared on its own, and the 08:12 UTC scheduled Job reconciled
        40 alerts. SMTP accepted one independent outage email and one recovery email. All 35
        terminal Job alerts matched native UIDs, one acknowledgment, one capture, and one SMTP
        acceptance each. See the
        [native recovery and delivery audit](tmp/tasks/dev/terminal-delivery-0810-20261129-4b2zHL1k/README.md).
  - [x] Trace the November 29 08:01 UTC CVAT autoscaler deadline. Both replicas placed its Pod
        and the alert-email bridge Pod on Haosu-09 after the 07:58:39 UTC reboot. Both Pods
        stayed Pending. The next scheduled autoscaler completed at 08:11:47 UTC. Exact runtime
        causes still need platform logs. See the
        [host and recovery timeline](tmp/tasks/dev/cvat-autoscaler-0801-20261129-ajExWe/README.md).
  - [x] Check the three ChirpStack archive monitor deadlines after the Haosu-09 reboot. Two
        Pods stayed Pending. One backup monitor started and hit its deadline. Both 08:03 UTC
        schedules passed. One replica saw the archive stale alert pending, and neither saw
        either stale alert fire. See the
        [monitor and host timeline](tmp/tasks/dev/chirpstack-deadman-0801-20261129-WHFHBr/README.md).
  - [x] Trace the November 29 11:45 UTC email bridge failure. The bridge timed out opening a
        TCP connection to load saved state after the worker rebooted. The next scheduled run
        succeeded. Three read-only API requests passed on each of two nodes, including the
        incident node. No terminal notifications or captures were pending at 11:50 UTC. See the
        [failure and recovery checks](tmp/tasks/dev/bridge-failure-1145-20261129-6qFhducF/README.md).
  - [x] Prepare one retry for a Kubernetes timeout when the email bridge reads saved state. The
        timeout shares the existing two-retry budget. State writes get one attempt. The full
        repository checks passed. The package recovered from a real socket timeout and returned
        the original saved state under the bridge's pinned Linux Python image. See the
        [state read retry checks](tmp/tasks/dev/bridge-state-get-retry-20261129-XKLWGnno/README.md).
  - [x] Publish and deploy the bridge state read retry. GitLab job 200061 published the
        reviewed image from protected main. The live CronJob changed only the initializer
        image. The 16:25 UTC scheduled Job used that digest and reconciled 41 firing alerts.
        All 48 focused tests passed. See the
        [publication and rollout checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md).
  - [x] Verify a combined release for the bridge retry and mirror readback fix. All 60 focused
        tests passed. Protected main matches all four reviewed files and both image input
        hashes. See the
        [combined release checks](tmp/tasks/dev/combined-release-auth-20261129-r4I4p2/README.md)
        and [pipeline checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md).
  - [x] Diagnose CPU throttling alerts on the TimescaleDB SQL probe and GitLab runner manager.
        The probe's five-minute CPU rate peaked at 7.4 millicores. All five native SQL checks
        passed within 0.31 seconds. The manager peaked at 3.0 millicores. The latest CI
        pipeline finished before its alert started. Both CPU budgets stay in place. See the
        [alert and workload checks](tmp/tasks/dev/cpu-throttling-20261129-J9IBWbWE/README.md).
  - [x] Right-size the two alert-audit API replicas. Each Pod now requests 500 millicores and
        512 MiB through both its schema check and API container. The change freed one CPU and 3
        GiB across both Pods. All 133 rollout samples showed two ready endpoints. Both new
        replicas passed 38 live checks each. The scheduled email bridge also completed. See the
        [resource and rollout checks](tmp/tasks/dev/alert-audit-sizing-20261129-7PW06ZZj/README.md).
  - [x] Recover the November 29 12:21 UTC Central alert-audit backup. The scheduled upload and
        first catch-up timed out. Both failed prefixes later returned zero versions and delete
        markers. The 13:02 catch-up restored coverage. The original 13:21 schedule completed at
        13:21:27 UTC. A separate reader verified both private object versions. The isolated
        restore matched both table fingerprints and recovered 6,224 events. All three
        monitoring routes cleared the warning. SMTP accepted one failure and one recovery
        email. The gateway owner still needs request logs to diagnose the upload failures. See
        the
        [gateway checks](tmp/tasks/dev/central-audit-1221-20261129-ZUK20Uiq/followup-1237.md),
        [catch-up restore](tmp/tasks/dev/central-audit-recovery-1301-20261129-8SQGUaz3/README.md),
        and
        [scheduled restore and recovery](tmp/tasks/dev/central-audit-1321-20261129-eTCaTmbv/README.md).
  - [x] Verify the November 29 14:21 UTC Central alert-audit backup. The original scheduled Job
        completed at 14:21:18 UTC. A separate reader verified both private versions and
        restored 6,225 audit events with both table fingerprints matched. All three monitoring
        routes recorded the exact completion by 14:22:17 UTC. See the
        [scheduled restore and monitoring checks](tmp/tasks/dev/central-audit-1421-20261129-0muJDHyX/README.md).
  - [x] Verify the November 29 15:21 UTC Central alert-audit backup. A separate reader verified
        both private versions. An isolated restore matched both table fingerprints and
        recovered 6,225 audit events. All three monitoring routes matched the original
        completion at 15:22:23 UTC. See the
        [scheduled restore and monitoring checks](tmp/tasks/dev/central-audit-1521-20261129-lEaZSt/README.md).
  - [x] Verify the November 29 16:21 UTC Central alert-audit backup. The original Job completed
        at 16:21:24 UTC. A separate reader verified both private versions. The isolated restore
        matched both table fingerprints and recovered 6,225 events. All three monitoring routes
        matched the native completion. See the
        [scheduled restore](tmp/tasks/dev/central-audit-1621-20261129-7N0kYb/README.md).
  - [x] Verify the November 29 18:21 UTC Central alert-audit backup. Both private versions and
        both table fingerprints matched. The restore recovered 6,225 audit events. Both
        replicas and the public route matched the native completion. See the
        [scheduled restore](tmp/tasks/dev/central-audit-1821-20261129-q1auuqjq/README.md).
  - [x] Verify the November 29 19:21 UTC Central alert-audit backup. Both private versions and
        table fingerprints matched. The restore recovered 6,225 audit events. All three
        monitoring routes matched the native completion by 19:23 UTC. See the
        [scheduled restore](tmp/tasks/dev/central-audit-1921-20261129/README.md).
  - [x] Verify the November 29 20:21 UTC Central alert-audit backup. Both private versions and
        both table fingerprints matched. The restore recovered 6,225 audit events. The first
        fresh scrapes finished an estimated 73 to 82 seconds after the Job. See the
        [scheduled restore and scrape timing](tmp/tasks/dev/central-audit-2021-20261129-Lpwlx2ag/README.md).
  - [x] Verify the November 29 22:21 UTC Central alert-audit backup. The independent restore
        matched both private object versions and both table fingerprints. It recovered 6,225
        audit events. All three monitoring routes matched the native completion at 22:21:19
        UTC. See the
        [scheduled restore](tmp/tasks/dev/central-audit-2221-20261129-eri0Tna2/README.md).
  - [x] Verify the November 29 21:21 UTC Central alert-audit backup. The isolated restore
        matched both table fingerprints and recovered 6,225 audit events. All three monitoring
        routes matched the native completion by 21:23:25 UTC. See the
        [scheduled restore](tmp/tasks/dev/central-audit-2121-20261129-p0k2FBy1/README.md).
  - [x] Verify the November 29 17:21 UTC Central alert-audit backup. A separate reader verified
        both private versions. The isolated restore matched both table fingerprints and
        recovered 6,225 events. All three monitoring routes matched the native completion on
        recheck. See the
        [scheduled restore](tmp/tasks/dev/central-audit-1721-20261129-aaK3P5/README.md).
  - [x] Bind the November 29 08:01 UTC Haosu-09 incident to the original scheduled Jobs. Five
        Jobs across the bridge, both ChirpStack watchdogs, and the CVAT import autoscaler
        reached their deadlines. Both replicas recorded nine sandbox creation errors, 16
        container creation errors, and 24 sandbox stop errors. All four schedules resumed. The
        root cause still needs platform runtime logs. See the
        [Job and kubelet comparison](tmp/tasks/dev/haosu09-bridge-controls-20261129-MpOPTo76/README.md).
  - [x] Verify the November 29 regional S3 artifact writers and independent destination reads.
        The Central reader downloaded 86,660 compute logs. The East reader downloaded 86,663.
        Both counts matched the scheduled writers. Each reader verified eight approval archive
        hashes, and both original reader Jobs completed. See the
        [writer and readback evidence](tmp/tasks/dev/regional-artifact-recheck-20261129-EcExkfIL/README.md).
  - [x] Verify the November 29 09:00 UTC West unsorted-media sorter and its report objects. The
        scheduled Job completed at 09:01:38 UTC. Independent West S3 reads matched all three
        report versions. The sorter inventoried 84,000 files and reused 99 set results. All
        three monitoring routes matched the native completion. See the
        [native Job and exact report versions](tmp/tasks/dev/sorter-0900-20261129-xaYKDMQW/README.md).
  - [x] Verify the November 29 09:11 UTC direct ODM batch-state backup. The scheduled Job
        completed at 09:11:29 UTC. A separate West S3 read matched the archive SHA-256 and
        restored all 158 files from the exact object version. Both replicas and the public
        route matched the completion. See the
        [native Job and isolated restore](tmp/tasks/dev/direct-odm-backup-0911-20261129-mxxMOJex/README.md).
  - [x] Verify the November 29 09:15 UTC Weather.gov sync. The scheduled Job completed at
        09:17:53 UTC. Both ThingsBoard copies matched 240 fields for 120 KSTS observations. The
        three monitoring routes matched the completion after a brief scrape difference. See the
        [source readback and scrape samples](tmp/tasks/dev/weather-0915-20261129-M0g5LV4l/README.md).
  - [x] Verify the November 29 11:15 UTC Weather.gov sync. The scheduled Job completed at
        11:17:47 UTC. Independent source reads matched 238 fields across 119 KSTS observations
        in both ThingsBoard copies. All three monitoring routes matched the completion. See the
        [source readback and monitoring checks](tmp/tasks/dev/weather-1115-20261129-AlDuX1Vd/README.md).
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
  - [x] Verify the November 29 02:21 UTC Central alert-audit backup. The original Job completed
        at 02:21:18 UTC. Independent readback verified both private versions. The isolated
        restore matched both table fingerprints and recovered 6,176 audit events. Both named
        replicas and the public endpoint matched the completion. See the
        [exact object and restore checks](tmp/tasks/dev/central-audit-0221-20261129-3gKN3gkw/README.md).
  - [x] Verify the November 29 04:21 UTC Central alert-audit backup. The scheduled Job
        completed at 04:21:32 UTC. A separate read verified both private versions. The isolated
        restore matched both table fingerprints and recovered 6,196 events. Both named replicas
        and the public endpoint matched the native completion. See the
        [native completion and isolated restore](tmp/tasks/dev/central-audit-0421-20261129-HyB3zk4Z/README.md).
  - [x] Verify the November 29 05:21 UTC Central alert-audit backup. The scheduled Job
        completed at 05:21:25 UTC. An independent read verified both private versions after a
        TLS timeout. The isolated restore matched both table fingerprints and recovered 6,208
        events. All three monitoring routes matched the native completion. See the
        [backup and isolated restore](tmp/tasks/dev/central-audit-0521-20261129-dvVRaChD/README.md).
  - [x] Verify the November 29 06:21 UTC Central alert-audit backup. The scheduled Job
        completed at 06:21:29 UTC. A separate reader verified both private versions. The
        isolated restore matched both table fingerprints and recovered 6,211 events. All three
        monitoring routes matched the native completion. See the
        [backup and isolated restore](tmp/tasks/dev/central-audit-0621-20261129-1iJ0pVIp/README.md).
  - [x] Verify the November 29 07:21 UTC Central alert-audit backup. The scheduled Job
        completed at 07:21:21 UTC. A separate reader verified both private object versions. The
        isolated restore matched both table fingerprints and recovered 6,214 audit events. All
        three monitoring routes matched the native completion. See the
        [backup and isolated restore](tmp/tasks/dev/central-audit-0721-20261129-enxQKN9G/README.md).
  - [x] Verify the November 29 09:21 UTC Central alert-audit backup. The scheduled Job
        completed at 09:21:23 UTC. A separate reader verified both private object versions. The
        isolated restore matched both table fingerprints and recovered 6,220 audit events. See
        the
        [restore and monitoring evidence](tmp/tasks/dev/central-audit-0921-20261129-bVLx57GT/README.md).
  - [x] Verify the November 29 11:21 UTC Central alert-audit backup. The scheduled Job
        completed at 11:21:19 UTC. Independent reads matched both private versions. The
        isolated restore matched both table fingerprints and recovered 6,220 audit events. All
        three monitoring routes matched the native completion by 11:21:59 UTC. See the
        [restore and monitoring checks](tmp/tasks/dev/central-audit-1121-20261129-Qe0ozzLT/README.md).
  - [x] Verify West alert-audit backup recovery after the November 29 failures. The 01:11 UTC
        Job failed at DNS resolution and left no object versions. The 02:11 Job published a
        restorable archive before its retention scan timed out. Both private receipt versions
        have identical bytes. The 03:11 Job passed, and the isolated restore matched both table
        fingerprints. See the
        [exact versions and recovery checks](tmp/tasks/dev/west-audit-0311-20261129-I3ITJhUX/README.md).
  - [x] Verify the November 29 04:11 UTC West backup. The scheduled Job completed at 04:13:27
        UTC. A separate read verified both private versions. The isolated restore matched both
        table fingerprints and recovered 6,194 audit events. See the
        [native completion and isolated restore](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/west/README.md).
  - [x] Verify the November 29 05:11 UTC West backup. The natural Job completed at 05:11:10
        UTC. A separate read verified both private versions. The isolated restore matched both
        table fingerprints and recovered 6,207 audit events. All three monitoring routes
        matched the completion. See the
        [scheduled restore and monitoring](tmp/tasks/dev/west-audit-0511-20261129-RVeV1kUc/README.md).
  - [x] Verify the November 29 06:11 UTC West backup. The scheduled Job completed at 06:11:14
        UTC. A separate reader verified both private object versions. The isolated restore
        matched both table fingerprints and recovered 6,211 events. All three monitoring routes
        matched the completion. See the
        [scheduled restore and monitoring](tmp/tasks/dev/west-audit-0611-20261129-xD7Qm7L1/README.md).
  - [x] Verify the November 29 07:11 UTC West backup. The scheduled Job completed at 07:11:13
        UTC. A separate reader verified both private object versions. The isolated restore
        matched both table fingerprints and recovered 6,214 events. All three monitoring routes
        matched the completion. See the
        [scheduled restore and monitoring](tmp/tasks/dev/west-audit-0711-20261129-aieKECED/README.md).
  - [x] Verify the November 29 11:11 UTC West backup. The scheduled Job completed at 11:11:14
        UTC. A separate reader verified both private object versions. The isolated restore
        matched both table fingerprints and recovered 6,220 audit events. All three monitoring
        routes matched the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-1111-20261129-ZLgW09nk/README.md).
  - [x] Verify the November 29 13:11 UTC West backup. The scheduled Job completed at 13:11:19
        UTC. A separate reader verified both private object versions. The isolated restore
        matched both table fingerprints and recovered 6,224 audit events. All three monitoring
        routes matched the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-1311-20261129-jPtVk9O4/README.md).
  - [x] Verify the November 29 14:11 UTC West backup. The scheduled Job completed at 14:11:11
        UTC. A separate reader verified both private object versions. The isolated restore
        matched both table fingerprints and recovered 6,225 audit events. All three monitoring
        routes matched the original completion. See the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-1411-20261129-nzQsqQ/README.md).
  - [x] Verify the November 29 23:11 UTC West alert-audit backup. The isolated restore matched
        both private versions and both table fingerprints and recovered 6,225 events. Both
        named replicas and the public route reported the native success by 23:13:14 UTC. See
        the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-2311-20261129-3WgLTHwW/README.md).
  - [x] Verify the November 29 22:11 UTC West alert-audit backup. A separate West reader
        verified both private object versions. The isolated restore matched both table
        fingerprints and recovered 6,225 audit events. All three monitoring routes matched the
        native completion at 22:11:12 UTC. See the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-2211-20261129-V9oSyb1d/README.md).
  - [x] Verify the November 29 15:11 UTC West backup. The original Job completed at 15:11:09
        UTC. A separate reader verified both private versions. The isolated restore matched
        both table fingerprints and recovered 6,225 audit events. All three monitoring routes
        matched the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/west-audit-1511-20261129-VOUnmK/README.md).
  - [x] Trace the November 29 11:02 UTC public readings API restart. Three liveness timeouts
        triggered the restart on Fiona. Both monitors recorded high host I/O pressure and no
        container OOM events. The other API replica stayed up, and standby probe and timeout
        counts did not increase. Both API endpoints recovered. The platform owner needs host
        logs to identify what drove the disk reads. See the
        [probe, host, and public read checks](tmp/tasks/dev/readings-api-restart-1102-20261129-FWH4iA8R/README.md).
  - [x] Verify the November 29 08:11 UTC West audit backup. The scheduled Job completed at
        08:11:14 UTC. A separate reader verified both private versions. The isolated restore
        matched both table fingerprints and recovered 6,219 audit events. All three monitoring
        routes reported the native completion. See the
        [scheduled restore and monitoring](tmp/tasks/dev/west-audit-0811-20261129-6Oq3JOMn/README.md).
  - [x] Verify the November 29 09:11 UTC West audit backup. The scheduled Job completed at
        09:11:08 UTC. A separate reader verified both private versions. The isolated restore
        matched both table fingerprints and recovered 6,220 audit events. All three monitoring
        routes matched the native completion. See the
        [scheduled restore and monitoring](tmp/tasks/dev/west-audit-0911-20261129-rOkfuoOU/README.md).
  - [x] Cover terminal failures of regional alert-audit backups. Both replicas reproduced each
        region's recorded failure and recovery. All three monitoring routes reported the 03:31
        East failure. SMTP accepted one warning. The full repository gate passed. See the
        [rule and delivery evidence](tmp/tasks/dev/audit-backup-run-alerts-0320-20261129-JADxtbPr/README.md).
  - [x] Verify the next scheduled East alert-audit backup and warning recovery. The 03:31 UTC
        Job failed at its anonymous S3 check. Its private archive restored 6,186 events. The
        run left no completion receipt. The 04:31 UTC Job completed at 04:31:25 UTC. A separate
        read verified both private versions and restored 6,199 events with both fingerprints
        matching. All three monitoring routes cleared the warning. SMTP accepted one recovery
        at 04:36:09 UTC. See the
        [original failure](tmp/tasks/dev/east-audit-0331-20261129-PzgGBcbc/README.md) and the
        [scheduled restore and warning recovery](tmp/tasks/dev/east-audit-0331-20261129-PzgGBcbc/scheduled-0431/README.md).
  - [x] Verify the November 29 05:31 UTC East alert-audit backup. The scheduled Job completed
        at 05:31:21 UTC. An independent reader verified both private object versions. The
        isolated restore matched both table fingerprints and recovered 6,210 events. See the
        [scheduled restore](tmp/tasks/dev/east-audit-0531-20261129-W7OzS2vh/scheduled-0531/README.md).
  - [x] Verify the November 29 06:31 UTC East alert-audit backup. The scheduled Job completed
        at 06:31:28 UTC. An independent reader verified both private object versions. The
        isolated restore matched both table fingerprints and recovered 6,212 events. All three
        monitoring routes matched the completion. See the
        [scheduled restore](tmp/tasks/dev/east-audit-0631-20261129-7pxx3hCq/scheduled-0631/README.md).
  - [x] Verify the November 29 07:31 UTC East alert-audit backup. The scheduled Job completed
        at 07:31:22 UTC. A separate reader verified both private versions. The isolated restore
        matched both table fingerprints and recovered 6,214 audit events. Both replicas picked
        up the completion on their first scrapes after it. The public route matched. See the
        [restore and scrape timing](tmp/tasks/dev/east-audit-0731-20261129-CT6TjNEm/scheduled-0731/README.md).
  - [x] Verify the November 29 08:30 UTC East ChirpStack archive copy. The scheduled Job
        completed at 08:32:26 UTC. A separate read-only Job matched the SHA-256 sidecars for
        all five encrypted files in the latest set. Both replicas and the public route matched
        the native completion. See the
        [copy and readback checks](tmp/tasks/dev/chirpstack-east-0830-20261129-RwFocc67/README.md).
  - [x] Verify the November 29 10:30 UTC East ChirpStack archive copy. The native Job completed
        at 10:33:06 UTC. A separate reader verified all five new set hashes on the original
        read-only claim. Both replicas and the public route matched the native completion. See
        the
        [copy and independent readback](tmp/tasks/dev/chirpstack-east-1030-20261129-0Jy0JBGE/README.md).
  - [x] Restore the November 29 ChirpStack core database from the 16:30 UTC East copy. The
        read-only claim returned the exact ciphertext. A disposable PostgreSQL instance
        restored 25 table data entries and returned 11 applications and 27 devices. The
        disposable Pod was removed. See the
        [core restore](tmp/tasks/dev/chirpstack-east-core-restore-20261129-z5gtgu/README.md).
  - [x] Restore the November 29 ChirpStack integration archive from the same East copy. The
        stream matched the ciphertext checksum and restored 772,700 application events and
        965,547 gateway frames. Both raw tables had zero empty payloads. The disposable Pod was
        removed. See the
        [integration restore](tmp/tasks/dev/chirpstack-east-integration-restore-20261129-B3ypKZ/README.md).
  - [x] Restore the November 29 Redis and MQTT state files from the same East copy. Redis
        loaded 3,118 keys. The primary broker reported 1,304,961 stored messages, and the
        archive broker reported 51. Both passed a local QoS 1 delivery check. See the
        [state restore](tmp/tasks/dev/chirpstack-east-state-restore-20261129-l55cda/README.md).
  - [x] Verify the restored November 29 ChirpStack application and state together. The four
        Studio ciphertexts matched their verified East copies. The isolated production image
        connected to the restored primary broker. Its authenticated API matched all 11
        applications and 27 devices. See the
        [combined application restore](tmp/tasks/dev/chirpstack-east-app-drill-20261129-Bb9qg7/README.md).
  - [x] Verify the November 29 08:31 UTC East alert-audit backup. The scheduled Job completed
        at 08:31:36 UTC. A separate reader verified both private versions, and the isolated
        restore matched both table fingerprints and recovered 6,220 audit events. Both named
        replicas and the public route reported the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-0831-20261129-k86aN1g8/scheduled-0831/README.md).
  - [x] Verify the November 29 09:31 UTC East alert-audit backup. A separate reader verified
        both private object versions. The isolated restore matched both table fingerprints and
        recovered 6,220 audit events. All three monitoring routes matched the native
        completion. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-0931-20261129-OU345qC9/scheduled-0931/README.md).
  - [x] Verify the November 29 10:31 UTC East alert-audit backup. A separate reader verified
        both private versions. The isolated restore matched both table fingerprints and
        recovered 6,220 audit events. All three monitoring routes matched the native completion
        by 10:33 UTC. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-1031-20261129-Afci2XeT/scheduled-1031/README.md).
  - [x] Verify the November 29 11:31 UTC East alert-audit backup. A separate reader verified
        both private versions. The isolated restore matched both table fingerprints and
        recovered 6,220 audit events. The replicas recorded the new result in successive
        successful scrapes. All three routes matched by 11:32:41 UTC. See the
        [restore and scrape checks](tmp/tasks/dev/east-audit-1131-20261129-4ybFnVSL/scheduled-1131/README.md).
  - [x] Verify the November 29 12:31 UTC East alert-audit backup. A separate reader verified
        both private object versions. An isolated PostgreSQL restore matched both table
        fingerprints and recovered 6,221 audit events. Both named monitoring replicas and the
        public route matched the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-1231-20261129-GzgVmUlI/README.md).
  - [x] Verify the November 29 13:31 UTC East alert-audit backup. A separate reader verified
        both private object versions. The isolated restore matched both table fingerprints and
        recovered 6,225 audit events. All three monitoring routes matched the native completion
        by 13:33:10 UTC. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-1331-20261129-lcC3kNqY/README.md).
  - [x] Verify the November 29 14:31 UTC East alert-audit backup. The original Job completed at
        14:31:24 UTC. A separate reader verified both private versions. The isolated restore
        matched both table fingerprints and recovered 6,225 audit events. All three monitoring
        routes matched the native completion. See the
        [restore and monitoring checks](tmp/tasks/dev/east-audit-1431-20261129-o36UnY/README.md).
  - [x] Verify the November 29 15:31 UTC East alert-audit backup. A separate reader verified
        both private versions. The isolated restore matched both table fingerprints and
        recovered 6,225 audit events. All three monitoring routes matched the native
        completion. See the
        [scheduled restore](tmp/tasks/dev/east-audit-1531-20261129-cQk4Pm/README.md).
  - [x] Verify the November 29 16:31 UTC East alert-audit backup. A separate restore verified
        both private versions and both table fingerprints. It recovered 6,225 events with zero
        S3 writes. All three monitoring routes matched the native success. See the
        [scheduled restore](tmp/tasks/dev/east-audit-1631-20261129-EMu0rm/README.md).
  - [x] Verify the November 29 18:31 UTC East alert-audit backup. A separate restore verified
        both private versions and both table fingerprints. It recovered 6,225 audit events. All
        three monitoring routes matched the native completion. See the
        [scheduled restore](tmp/tasks/dev/east-audit-1831-20261129-ow9_nx5c/README.md).
  - [x] Verify the November 29 19:31 UTC East alert-audit backup. The restore matched both
        private versions and table fingerprints and recovered 6,225 events. All three
        monitoring routes matched the native completion. See the
        [scheduled restore](tmp/tasks/dev/east-audit-1931-20261129/README.md).
  - [x] Verify the November 29 20:31 UTC East alert-audit backup and monitoring gap. The
        restore recovered 6,225 events. A 20:32:24 UTC metrics proxy OOM interrupted both
        replicas and reset 72 shared Job timers. The 35 IHV Job timers and four standby
        warnings kept their timers. All three routes matched the native completion by 20:34:01
        UTC. After the shared alerts returned, both audit databases recorded zero new SMTP
        acceptances in the three checked groups through 21:16 UTC. The bridge had no pending
        terminal notifications at 21:17 UTC. See the
        [restore and alert checks](tmp/tasks/dev/east-audit-2031-20261129-UNYmdXfQ/README.md)
        and
        [delivery follow-up](tmp/tasks/dev/alert-delivery-after-gap-2109-20261129-AK4QEwRR/README.md).
  - [x] Verify the November 29 22:31 UTC East alert-audit backup. The isolated restore matched
        both private versions and both table fingerprints and recovered 6,225 events. All three
        monitoring routes matched the native completion time of 22:31:38 UTC. See the
        [scheduled restore](tmp/tasks/dev/east-audit-2231-20261129-IrbLGTnA/README.md).
  - [x] Verify the November 29 21:31 UTC East alert-audit backup. The restore matched both
        private versions and both table fingerprints and recovered 6,225 events. The two
        replicas first observed the new completion in successful scrapes that finished about
        nine seconds apart. All three routes matched by 21:33:21 UTC. See the
        [scheduled restore and scrape timing](tmp/tasks/dev/east-audit-2131-20261129-c82N6nyp/README.md).
  - [x] Verify the November 29 17:31 UTC East alert-audit backup. Both private versions and
        both table fingerprints matched. The restore recovered 6,225 events. Both named
        replicas and the public route matched the native completion by 17:32:49 UTC. See the
        [scheduled restore](tmp/tasks/dev/east-audit-1731-20261129-ZCVAHW/README.md).
  - [x] Verify the November 28 coordinated East CVAT backup. A separate reader matched both
        receipts, the encrypted bundle, and all 337 private object versions. Application
        restore remains a separate check. See the
        [scheduled backup readback](tmp/tasks/dev/east-cvat-natural-1128-4hO0F1pq/README.md).
  - [x] Restore the November 28 East CVAT database and backend on disposable storage. Verify
        all six bundle member hashes, 69 logical table hashes, 64 sequences, four role names,
        and 56 backend files. See the
        [isolated database and backend checks](tmp/tasks/dev/east-cvat-bundle-restore-0700-20261129-dykESy5V/README.md).
  - [x] Finish the application restore of the November 28 scheduled East CVAT backup. CVAT
        matched 25 task IDs and 4,498 shapes across 36 jobs. Both selected PNGs matched their
        exact East versions. The export contained both images and the fixture annotation. The
        isolated fixture was removed. The November 30 schedule remains open. See the
        [scheduled backup application proof](tmp/tasks/dev/east-cvat-natural-app-20261128-76kZ4b/README.md).
  - [x] Verify the November 29 East CVAT catch-up. The standalone Job completed at 07:15:36
        UTC. A separate East reader verified both receipts, the encrypted bundle, and all 337
        private object versions. The next scheduled backup remains open. See the
        [native completion and exact readback](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/fallback-readback/README.md).
  - [x] Restore the November 29 East CVAT catch-up on disposable storage. Match all 69 logical
        table hashes, 64 sequences, four roles, and 56 backend files. An alternate TLS peer
        also returned the exact live backend image manifest. See the
        [isolated restore and image check](tmp/tasks/dev/east-cvat-bundle-restore-0731-20261129-X3MtxRLm/README.md).
  - [x] Verify CVAT login and restored task access on the November 29 East catch-up. The exact
        live CVAT 2.73.0 image returned HTTP 200 for login, the user record, and the restored
        task list. It listed 25 tasks. The local fixture used an internal network and removed
        all owned resources. See the
        [isolated application checks](tmp/tasks/dev/east-cvat-app-drill-20261129-3ManRFT9/README.md).
  - [x] Finish the isolated CVAT application drill for the November 29 East catch-up. The API
        matched 25 task IDs and 4,498 shapes across 36 jobs. It returned both selected PNGs
        byte for byte. The export ZIP contained both images and the new test annotation. The
        fixture was removed. Production controllers, ingress, claims, and all 337 source object
        versions passed postflight. See the
        [full offline restore](tmp/tasks/dev/east-cvat-full-drill-20261129-M6pe2qqo/README.md).
  - [x] Verify the East CVAT backup warnings and preflight the next scheduled image. Both
        monitoring replicas and the public route matched the native last success. SMTP accepted
        one email for the failed run and one for stale success. The pinned image passed on the
        original and catch-up hosts. The older registry peer still timed out from the original
        host. Verify the November 30 natural backup separately. See the
        [warning and image checks](tmp/tasks/dev/east-cvat-preflight-20261129-2SPxQCfV/README.md).
  - [x] Recheck the live East CVAT image pull on Fiona after the default DNS recovered. The
        existing Pod reached the registry on both default requests. A separate diagnostic on
        Fiona pulled the pinned image in 546 ms and passed its import and tool checks. The
        original scheduled run remains open. See the
        [same-node pull check](tmp/tasks/dev/central-audit-1521-20261129-lEaZSt/README.md#east-cvat-image-pull).
  - [x] Recheck the East CVAT backup image after the NRP ingress recurrence. Both prior hosts
        pulled the exact digest and passed the runtime checks. The workstation and cluster DNS
        samples recorded different answers by source and time. The November 30 scheduled run
        and readback remain pending. See the
        [image and DNS checks](tmp/tasks/dev/cvat-east-registry-1750-20261129-2WG8ZY/README.md).
  - [x] Arm a separate readback fallback for the November 30 East CVAT schedule. The original
        observer's timeout exits before its alternate peer attempt. The fallback waits for that
        observer to exit and checks the exact original Job and receipt before it reads the East
        versions. Six fixture checks passed. The scheduled run remains open. See the
        [timeout replay and fallback](tmp/tasks/dev/east-cvat-readback-fallback-20261129-HQXm7r/README.md).
  - [x] Arm a standby backup for the November 30 East CVAT schedule. The observer requires
        native deadline failure and evidence that the original backup container never started.
        Kubernetes accepted the dry run on the alternate host. Twelve tests passed. The
        scheduled backup and its readback remain pending. See the
        [observer and handoff checks](tmp/tasks/dev/east-cvat-catchup-1130-va_ypiq4/README.md).
  - [/] SKIP: Deploy the Pacific attachment alert guard in the shared rule. The candidate
    covers exporter gaps and matches each IHV attachment to consumers on its node. The
    monitoring owner needs to install and verify both recording rules and the alert. See the
    [exporter gap replay](tmp/tasks/dev/attachment-rule-1337-wQzy5keA/README.md) and the
    [node matching qualification](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/README.md).
    At 07:14 UTC both replicas still loaded the old rule. The full candidate replay added only
    the unused Tide-04 attachment. It kept the existing alert result in the other namespace.
    See the
    [full live comparison](tmp/tasks/dev/pacific-attachment-recheck-0713-20261129-2ZhCxRor/README.md).
    Both replicas still used the old rule at 14:44 UTC. The candidate again added only the
    unused Tide-04 attachment. The project account still lacks access to change the rule or
    inspect the attachment directly. See the
    [current rule recheck](tmp/tasks/dev/east-audit-1431-20261129-o36UnY/README.md#pacific-attachment-rule).
  - [x] Reproduce the Pacific attachment warning gap while the writer is active. Both replicas
        see Tide-02 and Tide-04 attached. The only consumer is on Tide-02. A match by claim
        hides both attachments. A match by claim and node returns Tide-04 on both replicas. The
        monitoring owner still needs to qualify the rule and the storage owner needs to inspect
        the attachment. See the
        [native consumer and rule comparison](tmp/tasks/dev/pacific-attachment-node-0432-20261129-VIknsuLR/README.md).

  - [x] Qualify node-aware Pacific attachment matching. Promtool and the full repository checks
        passed. A read-only replay on both named replicas returned only Tide-04. Both reviews
        found no blockers. See the
        [regression and live replay](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/README.md).
  - [/] SKIP: Apply the terminal phase guard to the shared waiting rule. The 09:19 UTC bridge
    Job failed before the main container started. Both replicas still reported the retained Pod
    as waiting. The maintained rule guard removed that result in both live replays. Both
    replicas kept the failed Job metric. On November 28 both replicas still loaded the original
    rule and marked two failed CI Pods as pending. The candidate removed both waiting results
    and kept the Job failure. See the
    [current replay](tmp/tasks/dev/replacement-proxy-0210-20261128-Izk9w6T3/proof.json). The
    project account cannot patch the shared rule. See the
    [live replay and native failure](tmp/tasks/dev/urgent-1316-goBW1gBt/waiting-alert.md). The
    November 29 replay found 112 firing samples for each failed Pod on each replica. The
    candidate removed every false waiting result and kept the native Job failure signal. No
    terminal waiting alert was firing at the current check. See the
    [24-hour replay](tmp/tasks/dev/terminal-waiting-recheck-20261129-mtpgjn/README.md).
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
  - [x] Report assigned Dagster run Pods that stay Pending past the 900-second grace period.
        GitLab job 199712 published the image. The native fixture verified assigned Pods at 899
        and 900 seconds and an unassigned Pod at 900 seconds. The 00:40 UTC health Job
        completed on the released digest. See the
        [runtime and scheduled verification](tmp/tasks/dev/operations-health-ci-replay-0026-JZqFRI/README.md).
  - [x] Restore startup for two Dagster Pods blocked on GitLab image pulls. Kubernetes replaced
        both never-started Pods under their original Jobs. Both replacements started with the
        pinned image. The sorted metadata step completed at 04:44:18 UTC. See the
        [registry and replacement checks](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/dagster.md).
  - [x] Verify the 04:50 UTC Dagster health check and both original runs. The sorted metadata
        and direct ODM runs completed on their original Job UIDs. The natural check completed
        at 04:50:30 UTC and reported four healthy run Pods. Both named replicas and the public
        route reported the new success and cleared the stale alert. See the
        [run and alert recovery](tmp/tasks/dev/dagster-health-0450-20261129-faVnfROp/README.md).
  - [x] Restore the 05:00 UTC Dagster restart. The old webserver Pod record held the Recreate
        rollout after the runtime removed its container. A UID-guarded cleanup released the
        replacement. The original Job completed at 05:07:42 UTC. Dagster passed its application
        check and all seven required daemon heartbeats were fresh. The scheduled STAC restart
        also completed, and the replacement returned seven collections. See the
        [rollout and application checks](tmp/tasks/dev/map-restarts-0500-20261129-ocgeBjAT/README.md).
  - [x] Restore the three Dagster steps blocked by registry timeouts at 05:10 UTC. All three
        steps completed under their original Job UIDs. The parent run completed at 05:21:43
        UTC. The 05:20 UTC health check passed, and all three monitoring routes matched the new
        success. See the
        [step, run, and health checks](tmp/tasks/dev/dagster-health-0510-20261129-hFMdlMMx/README.md).
  - [/] SKIP: Trace the intermittent NRP ingress peer `137.164.28.180`. A check from the
    workstation and a cluster Pod timed out on 17 of 20 requests to that peer. The same five
    hostnames answered all 20 requests through `67.58.51.132`. At 06:25 UTC the workstation and
    two cluster Pods timed out on 21 of 30 requests to the first peer. All 30 requests to the
    second peer returned HTTP. The platform owner needs ingress and Fullerton kubelet pull
    logs. See the
    [first observation](tmp/tasks/dev/ingress-peers-0527-20261129-pRrDD5ZD/README.md) and the
    [three-source recheck](tmp/tasks/dev/ingress-peer-recheck-0625-20261129-TzgXC8YD/README.md).
    The 06:47 UTC East CVAT backup hit the same address during its registry pull on
    `ucm-fiona01.ucmerced.edu`. A separate Pod on that node timed out on both registry requests
    through the affected peer. The alternate peer returned the expected HTTP 401 both times.
    See the
    [native pull and same-node controls](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/ingress.md).
    The same peer also blocked Kubernetes sign-in. A CLI-only route through a verified TLS peer
    refreshed access, and the standard CLI passed again. A standalone East CVAT fallback passed
    admission on the previous successful host. The handoff waits for the original deadline and
    checks that the backup container never started. See the
    [access recovery and fallback checks](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/fallback.md).
    The original Job reached `DeadlineExceeded` at 07:07:02 UTC without starting its backup
    container. The standalone catch-up started its backup container at 07:07:22 UTC on the
    admitted host and passed independent East readback. The next natural schedule still needs
    its own result. See the
    [original failure and catch-up startup](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/handoff.md).
    All three monitoring routes reported the original schedule failure at 07:10 UTC. The
    delivery audit records one SMTP acceptance. At 11:01 UTC, the workstation and two cluster
    Pods recorded 26 timeouts in 30 requests through `137.164.28.180`. The same 30 requests
    through `67.58.51.132` returned HTTP. The platform owner still needs the ingress and node
    logs. See the
    [11:01 peer comparison](tmp/tasks/dev/ingress-peer-recheck-1102-20261129-je2YqpZm/README.md).
    At 13:37 UTC the workstation resolved the old IPv4 address while a fresh DNS query returned
    the alternate. The old address failed five of six Prometheus checks. The alternate returned
    HTTP 200 six times and answered a Prometheus API query. Both internal replicas answered
    directly. See the
    [current DNS and peer checks](tmp/tasks/dev/urgent-waits-1336-20261129-zCoPr3Qj/README.md).
    At 15:03 UTC all six authoritative answers from the workstation and its default resolver
    omitted the old IPv4 address. The workstation and both test Pods reached Prometheus through
    their default routes. The old address still timed out on all seven forced requests. The
    advertised IPv6 route worked from only one test Pod. See the
    [authoritative DNS and TLS comparison](tmp/tasks/dev/ingress-dns-convergence-20261129-wbN8R6/README.md).
    At 17:41 and 17:44 UTC all six authoritative servers again returned `137.164.28.180`. The
    workstation's default Prometheus and CVAT checks timed out. The alternate peer answered all
    six pinned workstation checks. Both internal replicas were ready. The NRP owner needs the
    DNS routing decision and ingress logs for this window. See the
    [DNS recurrence and route checks](tmp/tasks/dev/ingress-peer-recurrence-1741-20261129-ajTfKf/README.md).
    At 21:28 UTC all six authoritative servers again returned the alternate IPv4 address. The
    default Prometheus, registry, and CVAT requests reached that address. The affected peer
    still timed out on 18 of 20 requests from the workstation and a cluster Pod. See the
    [DNS and paired route checks](tmp/tasks/dev/ingress-peer-recheck-2128-20261129-cCbm3i1A/README.md).
    At 21:35 UTC Kubernetes sign-in stalled on the affected peer again. Four direct IPv6 checks
    also timed out from the workstation. The default IPv4 checks passed, and the ordinary
    Kubernetes CLI recovered at 21:39 UTC. See the
    [issuer and IP family checks](tmp/tasks/dev/ingress-recurrence-2135-20261129-9h6Hcmpu/README.md).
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
  - [x] Restore ThingsBoard telemetry delivery after the November 29 queue timeouts. The Studio
        backlog recovered, and five scheduled PurpleAir observations matched both stores. The
        03:15 UTC Weather.gov Job delivered 126 observations. A separate read matched all 252
        fields in both ThingsBoard database copies. All three monitoring routes cleared the
        schedule alerts. Kafka had zero unavailable or under-replicated partitions and zero
        below minimum ISR. See the
        [scheduled weather readback](tmp/tasks/dev/weather-gov-readback-0241-20261129-yR2npfui/scheduled-0315/README.md)
        and the
        [earlier PurpleAir and broker checks](tmp/tasks/dev/purpleair-sustained-0250-20261129-OqQSv8W8/README.md).
  - [x] Restore 14 missing Weather.gov KSTS observations to ThingsBoard. One replay restored
        both measurement fields at each original timestamp. A separate read matched all 28
        fields in both database copies. See the
        [source comparison and recovery proof](tmp/tasks/dev/weather-gov-readback-0241-20261129-yR2npfui/README.md).
  - [x] Restore seven missing Weather.gov KSTS observations after the November 29 04:15 UTC Job
        failed. All three attempts timed out during the ThingsBoard TLS handshake. One replay
        restored the missing fields. An independent read matched all 254 fields in both
        ThingsBoard database copies for the retry window. See the
        [failure and recovery checks](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/weather/README.md).
  - [x] Verify the November 29 05:15 UTC Weather.gov sync. The first attempt hit a TLS timeout.
        The same Job completed at 05:23:24 UTC on its second attempt. An independent read
        matched all 242 fields at 121 timestamps in both ThingsBoard database copies. See the
        [scheduled recovery and readback](tmp/tasks/dev/pacific-watch-rearm-0417-20261129-LAYLOgsv/weather/next-0515/scheduled-0515/README.md).
  - [x] Verify the November 29 06:15 UTC Weather.gov sync. The scheduled Job completed at
        06:17:48 UTC on its first attempt. A separate read matched all 240 fields at 120
        timestamps in both ThingsBoard database copies. All three monitoring routes matched the
        completion. See the
        [scheduled checks](tmp/tasks/dev/weather-watch-0615-20261129-zIp52PU1/scheduled-0615/README.md).
  - [x] Verify the November 29 07:15 UTC Weather.gov sync. The scheduled Job completed at
        07:17:17 UTC. A separate read matched all 234 fields for 117 KSTS observations in both
        ThingsBoard database copies. All three monitoring routes matched the completion. See
        the
        [source and database checks](tmp/tasks/dev/weather-watch-0715-20261129-JNWJyyia/scheduled-0715/README.md).
  - [x] Verify the November 29 08:15 UTC Weather.gov sync. The scheduled Job completed at
        08:18:43 UTC. An independent read matched 116 KSTS observations and all 232 fields in
        both ThingsBoard database copies. All three monitoring routes matched. See the
        [source and database checks](tmp/tasks/dev/weather-0815-20261129-dJscmJWL/scheduled-0815/README.md).
  - [x] Verify the ChirpStack archive backlog cleared after the ThingsBoard outage. The Studio
        watchdog found three pending deliveries, with the oldest about four seconds old. The
        02:39 scheduled check passed. Both named replicas and the public route cleared its
        alerts. See the
        [watchdog and monitoring proof](tmp/tasks/dev/chirpstack-deadman-recovery-0237-20261129-T49uJJv4/README.md).
  - [x] Restore five missing PurpleAir observations from the November 29 02:00 and 02:10 UTC
        Jobs. The 02:30 scheduled observation matched both stores. One guarded replay restored
        all five earlier records. Independent readback matched the original hashes in InfluxDB
        and both ThingsBoard database copies. See the
        [exact replay and readback](tmp/tasks/dev/purpleair-recovery-0230-20261129-vAoWzM98/README.md).
  - [x] Verify the November 29 02:20 PurpleAir acknowledgement in ThingsBoard. Both database
        copies lacked all fields after several reads. A single replay restored the exact
        observation. Independent readback matched all 25 fields in both copies. See the
        [original acknowledgement and recovery proof](tmp/tasks/dev/purpleair-ack-0220-20261129-HSdukdC7/README.md).
  - [x] Verify the November 29 05:10, 05:20, and 05:30 UTC PurpleAir Jobs. Independent readers
        matched all three source hashes in InfluxDB and both checked ThingsBoard database
        copies. The native Kafka check found zero unavailable or under-replicated partitions
        and zero below minimum ISR. See the
        [scheduled readback and broker check](tmp/tasks/dev/purpleair-delivery-0530-20261129-WbWZ33St/README.md).
  - [x] Verify the November 29 06:00, 06:10, and 06:20 UTC PurpleAir Jobs. InfluxDB and both
        ThingsBoard database copies matched all three source hashes. Each ThingsBoard copy
        matched 25 fields per observation. All three Kafka brokers kept their identities. Kafka
        reported zero unavailable or under-replicated partitions and zero below minimum ISR.
        See the
        [scheduled readback and broker check](tmp/tasks/dev/purpleair-delivery-0620-20261129-3cvSGjCB/README.md).
  - [x] Restore CVAT nginx after the second November 28 Redis restart. The replacement uses TCP
        liveness and application HTTP readiness on the tested West host. Both original claims
        mounted and the replacement became the sole ready endpoint. Both public routes returned
        HTTP 200 three times. Release the temporary host guard during the next verified
        placement rollout. See the
        [rollout and mount proof](tmp/tasks/dev/cvat-nginx-rollout-0223-20261129-DjCuNR2V/README.md),
        the
        [probe qualification](tmp/tasks/dev/cvat-nginx-liveness-0207-20261129-UacCooGN/README.md),
        and the
        [unresolved Redis storage evidence](tmp/tasks/dev/cvat-redis-0143-20261129-LZMC3SRR/README.md).
  - [/] Trace the two November 29 reboots on the CVAT backend host. On both monitoring
    replicas, the boots at 11:42:22 and 12:39:52 UTC preceded paired backend and nginx exit
    records by 140 seconds. Both containers restarted on the same Pod. CVAT is now Ready, and
    all six public API checks returned HTTP 200. The platform owner needs host and kubelet logs
    for both boot windows. See the
    [node and container timeline](tmp/tasks/dev/east-audit-1531-20261129-cQk4Pm/README.md#cvat-backend-restarts).
  - [x] Verify alternate West storage access for the CVAT backend. The production image mounted
        both original claims read-only on `rci-tide-cpu-03.sdsu.edu` with one CPU and 2 GiB
        requested. Server dry run accepted the host change. The live Pod kept its sole ready
        endpoint, and six public requests returned HTTP 200. See the
        [mount and placement checks](tmp/tasks/dev/cvat-alternate-west-20261129-mctwLt/README.md).
  - [x] Verify isolated CVAT startup on the same alternate West node. The pinned backend and
        nginx returned three HTTP 200 responses with local dependencies and both original
        claims mounted read-only. The live Deployment and endpoint stayed in place. A
        production placement rollout with live dependencies remains open. See the
        [startup and public checks](tmp/tasks/dev/cvat-alternate-startup-20261129-wv7oZ4/README.md).
  - [x] Verify the alternate West node can reach the live CVAT dependencies. PostgreSQL
        accepted a read-only TLS connection. Both cache services answered PING, and the policy
        service returned HTTP 200. The current CVAT endpoint stayed ready. See the
        [native dependency checks](tmp/tasks/dev/cvat-tide-live-dependencies-20261129-Jy7gIs/README.md).
  - [x] Restore the two Dagster runs held during the West CephFS incident. Both original Pods
        passed their mounts and succeeded. The original Jobs completed at 04:06:25 and 04:09:13
        UTC. See the
        [Pod, Job, and capacity checks](tmp/tasks/dev/cvat-warm-backend-0338-20261128-bjNXHcFo/README.md#dagster-and-west-capacity).
  - [/] Qualify CPU-only verification for unchanged nightly reference ingestion. The original
    GPU Job completed at 12:13:09 UTC and reused all 777 PDFs. Separate CPU checks matched all
    source objects, the checkpoint, and both Qdrant indexes. MCP commit `a29edfa` adds the
    suspended CPU-first schedule and preserves one GPU writer for changed inputs. The candidate
    passed server dry run. The CPU image context matches the CI plan. The protected MCP branch
    has no runner with the required tag. The project account cannot create the admission policy
    binding for the restricted launcher. Keep the GPU schedule active. See the
    [native checks](tmp/tasks/dev/reference-gpu-admission-1202-Lf5RGmXI/README.md) and
    [build and access checks](tmp/tasks/dev/reference-cpu-ci-0044-CYqbZf/README.md).
  - [x] Reconcile existing archive receipts before retrying a lost capture. The live bridge
        image recovered all three B-North capture receipts for the exact Job UID. The check
        used no writes and started no capture. The delivery audit still has one SMTP acceptance
        for that UID. See the
        [native readback and delivery audit](tmp/tasks/dev/bridge-capture-reuse-live-0031-GZqFXF/README.md).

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
  - [x] Verify the November 27 East seed finished on its original claims. The writer completed
        at 03:52:25 UTC on November 29. Its receipt records 1,003,258 files and
        8,928,888,048,882 bytes. Both checksum Jobs completed all five Pods. The independent
        readback is running on the original East claim. Both daily schedules remain suspended.
        See the
        [writer receipt and readback handoff](tmp/tasks/dev/east-seed-completion-0401-20261129-dRdR3SOs/README.md).
  - [x] Verify the original East reader resumed after its metadata wait. Its destination
        checksum process advanced from 148.60 GB to 163.15 GB across three samples. The Pacific
        writer still waits in CephFS metadata on its original claims. Both daily schedules
        remain suspended. See the
        [regional process and Job checks](tmp/tasks/dev/monitoring-rule-drift-1144-20261129-wK9AaGYT/regional-progress.md).
  - [x] Check the November 29 East readback deadline and memory use. The original reader
        averaged 56.78 MB/s over 39 minutes. It needs about 37 MB/s for its current deadline.
        The cgroup reported zero memory limit or OOM events. The Pacific writer still waits on
        CephFS metadata. Both mirror schedules remain suspended. See the
        [deadline and resource check](tmp/tasks/dev/mirror-deadline-20261129-wDILOd/README.md).
  - [x] Recheck both original media Jobs at 19:09 UTC. The East reader advanced 734.13 GB at
        49.03 MB/s and needs 36.06 MB/s to meet its deadline. The Pacific writer still waits in
        CephFS metadata. Both schedules remain suspended. See the
        [live process and schedule checks](tmp/tasks/dev/regional-mirror-wait-1910-20261129/README.md).
  - GitLab job 199336 published the verified mirror image. An earlier seed ran on the original
    claims. The initial copy finished, and the writer published two West and three East
    checksum assignments for 998,928 files at 10:08 UTC. All five readers reached Ready. The
    fifth became Ready at 10:53 UTC on its original Pod and the pinned image. Its pull event
    records 4.962 seconds and nearly two hours including waiting. Both Prometheus replicas
    recorded a failed runtime pull of more than three hours on the same node. The writer had no
    shard reports at this check. An observer checked the exact Job UIDs. See the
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
  - [/] Publish and qualify the readback metadata improvement. The local worker checks each
    receipt path with one metadata lookup. It rejects nonregular file entries before the full
    checksum pass. Both focused regressions and the independent reviews passed. An isolated
    Kubernetes Job verified both source hashes against the CI inputs. It checked two files with
    the source absent and rejected a FIFO. The exact candidate passed `make all` with 7,325
    main tests, 174 Dagster tests, and nine skips. GitLab returned no pipeline for that commit.
    Verify the published image and the full destination readback. Keep the ongoing readback on
    its pinned image. See the
    [full gate and CI lookup](tmp/tasks/dev/mirror-metadata-full-gate-20261129-v5aJTDMN/README.md)
    and the
    [readback metadata checks](tmp/tasks/dev/mirror-readback-metadata-0602-20261129-5VuGTHX3/README.md).
    Local release commit `40619e03` contains the worker and tests on the verified protected
    main tip. All 35 focused tests passed, and the image inputs match the full-gate candidate.
    GitLab job 200062 published the image from protected main `f5a95d93`. The pinned image
    matched both packaged files and verified two destination files with zero writes or source
    access. It rejected a FIFO. The ongoing full readback keeps its existing digest. See the
    [published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md).
    A Kubernetes fixture on the published digest verified 998,928 empty files. It ran at one
    CPU with a 2 GiB limit and peaked at 1,896 MiB. It recorded zero limit hits or OOM events.
    The full production readback remains open. See the
    [native fixture result](tmp/tasks/dev/mirror-full-size-ci-1951-20261129/README.md).
  - [x] Check admission for the coordinated East schedule on the published mirror image. The
        server admitted all three suspended schedules and their Job and Pod templates. Two West
        and three destination readers each request one CPU and 2 GiB in the candidate. The
        combined CPU request falls from 12 to seven. Both live holds and both active seed Jobs
        remained intact. See the
        [admission and hold checks](tmp/tasks/dev/east-mirror-ci-schedule-20261129-IdFSmA/README.md).
  - [x] Measure West and East checksum throughput with one CPU per reader. All five Jobs on the
        published digest matched their part of the 396-file sample. West read at 250.56 MB/s,
        and East read at 146.07 MB/s. Both live holds and both active Jobs remained intact. The
        full daily run still needs qualification. See the
        [native read checks](tmp/tasks/dev/mirror-one-cpu-throughput-20261129-QlvhKF/README.md).
  - [x] Set the coordinated East and Pacific reader budget to one CPU and 2 GiB per Pod. Server
        dry runs admitted both rendered plans. Both schedules remain suspended. See the
        [render and admission checks](tmp/tasks/dev/mirror-reader-budget-20261129-FylR9E/README.md).
  - The pending East readback now requests one CPU, 4 GiB of memory, and 2 GiB of scratch. The
    observer and admission supervisor track the original seed and indexed Jobs. See the
    [readback budget and admission](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
  - Pacific's read-only inventory checked 1,000,768 paths and cleared the reserve check. The
    original writer was OOM-killed during the initial copy. The pinned retry requests one CPU
    and 2 GiB on the original claims. It started after a West claim mount timeout and began
    inventory at 01:46 UTC. Both verification observers track the new writer UID. Keep both
    schedules suspended through independent readback. See the
    [retry and mount checks](tmp/tasks/dev/pacific-oom-0130-20261129-taRULWcT/README.md).
  - The Pacific retry opened its destination lock file and waited on CephFS metadata before the
    initial transfer. Its CPU counters stayed flat through 03:04 UTC. The cgroup had zero limit
    hits or OOM events. Both monitoring replicas saw slow Pacific metadata I/O and requests
    throughout the sampled window. The storage owner needs the pending request and client
    session for this writer. See the
    [writer, claim, and Ceph checks](tmp/tasks/dev/pacific-metadata-wait-0301-20261129-YuDbJq0P/README.md).
    At 05:59 UTC the kernel showed the Pacific writer already held its exclusive lock. The East
    reader held its shared lock. Both waited on CephFS metadata in both samples. The Pacific
    writer's CPU and I/O counters stayed flat. Both monitoring replicas still reported Pacific
    slow metadata requests and five incomplete data placement groups. See the
    [kernel locks and storage evidence](tmp/tasks/dev/regional-metadata-wait-0558-20261129-9zTwsWdp/README.md).
  - [x] Bind the stalled Pacific writer mount to its original CSI volume and metadata service.
        Both replicas matched the subvolume and reported two client IDs on `mds.pacific-b`. The
        writer kept the same lock and counters through 09:08 UTC. The storage owner still needs
        to match the Tide-02 session to its pending request. See the
        [mount and metadata service evidence](tmp/tasks/dev/pacific-mds-route-0904-20261129-mtPFjst6/README.md).
        At 15:17 UTC both replicas still reported the same two client IDs. The 21 sampled
        client metrics have no client host or mount label. The writer still has the same read
        counter. See the
        [session visibility check](tmp/tasks/dev/west-audit-1511-20261129-VOUnmK/README.md#pacific-client-visibility).
  - [x] Read Pacific mirror metadata on an alternate node. The read-only Job opened the
        original lock inode. The current writer still held that lock and waited in CephFS.
        Kubernetes admitted a suspended alternative in a server dry run. The writer remains
        active and both schedules remain suspended. See the
        [metadata and admission checks](tmp/tasks/dev/pacific-alternate-metadata-1743-20261129-FAlw4O/README.md).
  - [x] Locate the stalled Pacific writer within its startup. Two read-only Jobs found its
        exact verification binding and confirmed the exclusive lock from another node. The
        writer still waits in CephFS before initial transfer. The storage owner needs its
        pending metadata request. See the
        [session and lock checks](tmp/tasks/dev/pacific-relay-stage-20261129-kvpg78xg/README.md).
  - [x] Explain the shared 12-hour warnings for the original East and Pacific Jobs. Both Jobs
        have 72-hour deadlines. The East read advanced at 44.70 MB/s, above the 36.74 MB/s
        needed by its deadline. Pacific still waits on CephFS metadata. Both audit copies found
        zero IHV email acceptances. See the
        [live warning checks](tmp/tasks/dev/mirror-age-warning-20261129-1tpyju/README.md).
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

- [x] Restore the alert-audit backup image publication. GitLab retry 199709 published the
      verified backup digest with the updated Expat pin and Central redirect diagnostics. The
      00:21 UTC Central Job completed on the new image. The reader verified both private object
      versions and restored both PostgreSQL tables. Both fingerprints and all three monitoring
      routes matched. See the
      [Central release and restore](tmp/tasks/dev/central-audit-candidate-0014-xXsBPm/README.md),
      the [archive runtime rollout](tmp/tasks/dev/bridge-archive-read-2356-Vu0ISg/README.md),
      and the [published mirror fixture](tmp/tasks/dev/mirror-ci-replay-2357-hKscvf/README.md).

- [x] Measure and lower the direct ODM Dagster run worker requests. GitLab retry 199707
      published the verified digest. The launcher, daemon, and webserver use it. The 00:20 UTC
      worker completed at 00:22:34 UTC with requests of one CPU and 4 GiB. The standalone ODM
      control kept four CPUs and 16 GiB. See the
      [rollout and scheduled worker checks](tmp/tasks/dev/dagster-resize-deploy-0009-jKuVAm/README.md).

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
  [20:21 backup and scrape timing](tmp/tasks/dev/central-2021-20261126-K527ai/README.md).
  GitLab job 199709 published the redirect diagnostics. The live Central schedule uses its
  digest. The November 29 02:21 UTC Job completed on that digest, and a separate restore
  matched both table fingerprints. Use the diagnostics on the next HTTP 302 to correlate the
  request with gateway logs. See the
  [release and redirect fixture](tmp/tasks/dev/central-audit-candidate-0014-xXsBPm/README.md)
  and the [scheduled restore](tmp/tasks/dev/central-audit-0221-20261129-3gKN3gkw/README.md).
  Unsigned HEAD requests reproduced Central redirects from three clients. A matched-address
  check returned three Central redirects and HTTP 200 for every West and East request. The
  Central HAProxy backend and server counters rose in the receipt PUT and matched HEAD windows.
  The matched HEAD peer maps to an HAProxy Pod with one new 3xx from `srv002`. The gateway
  owner needs request logs and the server slot mapping to identify the HTTP 302 responses. On
  November 29, all 12 matched requests passed on the current shared address. All six requests
  to the historical address timed out across the three regions. The 10:21 UTC backup
  independently restored 6,220 audit events. See the
  [paired route checks and restore](tmp/tasks/dev/central-redirect-recheck-20261129-uzrGVv8Q/README.md).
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

- [x] Reconcile the failed East Dagster artifact backup. The November 24 catch-up matched
      134,537 files and found one checksum difference. The next scheduled Job failed and its
      Pod is absent. A read-only East Job completed a full comparison with the unpublished
      catch-up receipt. It matched 134,537 files and found no missing files. The only
      difference is the newer East survey journal. The November 23 published receipt points to
      a retained zero-filled journal. The CronJob now copies and hashes one snapshot of the
      selected journal. The full gate and an isolated rclone fixture passed. The 20:13 Pacific
      writer omitted the live journal because its mtime was less than one hour old. The
      candidate selects the journal regardless of age and retains the bulk age filter. The full
      gate and native test passed. The live CronJob uses the corrected command. A stable read
      found different journal hashes. The East journal is dated November 24, and the West
      journal is dated November 26. Both contain nonzero data. A full West read at 12:05 UTC
      parsed all 55 product records. The June 8 Big 2 product retains a metadata Job failure.
      All 20 sampled direct ODM batch runs succeeded. The original writer finished at 11:45 UTC
      after matching all 136,064 files in its bulk receipt. That receipt omits the journal. The
      independent East reader finished at 16:53 UTC. It matched all 136,064 files in that
      receipt with zero differences. The updated local watcher saves admission evidence before
      creation. It can resume an existing reader after a lost response. The original November
      27 04:13 UTC writer started with the reviewed journal-inclusive template and became Ready
      on Fullerton. The local writer and reader reject a journal that lacks the opening JSON
      brace. The writer keeps the previous journal, receipt and success marker on rejection.
      The independent reader plan includes the guard. The original writer completed at 11:20:26
      UTC and reported 137,036 matching files. The independent reader finished at 11:36:42 UTC
      with the East claim mounted read-only. It matched all 137,036 file checksums, verified
      the single survey journal and its opening JSON brace, and reported zero differences. The
      guarded November 28 04:13 UTC writer completed at 11:55:44 UTC. The East-only reader
      completed at 12:28:00 UTC. It verified the same receipt and the survey journal. Both Jobs
      matched 137,268 files with zero differences. See the
      [scheduled writer and readback evidence](tmp/tasks/dev/east-dagster-qualified-1128-20261129-gO4ogJFL/README.md),
      [live writer guard and observer](tmp/tasks/dev/continued-waits-1643-igcjLfYc/east-dagster-guard.md),
      [qualified readback](tmp/tasks/dev/east-dagster-handoff-2344-20261126-S4guxB/qualified-1127.json),
      the
      [reader admission](tmp/tasks/dev/kafka-native-cpu-FJ0SzlrE/east-dagster-reader-admitted.json),
      the [journal guard checks](tmp/tasks/dev/east-journal-header-0557-OZkpqDN8/README.md),
      the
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
      journal contains 55 products, including one recorded failure. See the
      [full journal read](tmp/tasks/dev/east-journal-full-parse-2317-wgnjik/README.md).

- [x] Verify the latest direct ODM runs and live West survey journal on November 29. All 20
      sampled Dagster runs succeeded. The stable journal parsed 55 products. It recorded 54
      completed products and one failed product. Its SHA-256 differs from a zero-filled file of
      the same size. See the
      [live Dagster and journal checks](tmp/tasks/dev/dagster-direct-live-1418-20261129-fQy02sDg/README.md).

- [x] Verify the November 29 East Dagster artifact backup. The original 04:13 UTC writer
      completed at 11:21:46 UTC. The independent reader completed at 11:45:50 UTC on the
      original East claim. It verified all 138,064 files with zero differences. A separate Job
      matched the survey journal checksum and parsed all 55 product records. See the
      [writer and independent readback](tmp/tasks/dev/east-dagster-1129-20261129-i4jb9EQy/reader-handoff.md).
  - [x] Bind the independent reader to the new receipt. The reader became Ready on a separate
        node and mounted only the East destination, read-only. Its manifest contains exactly
        138,064 paths and one survey journal entry. The journal passed its opening-byte check.
  - [x] Parse the full survey journal from the published November 29 receipt. A separate
        read-only Job matched the checksum and parsed all 55 product records. The journal
        contains 54 completions and one failure. See the
        [receipt and full parse](tmp/tasks/dev/east-journal-parse-1145-20261129-VJRaMgkp/README.md).
  - [x] Verify the readback handoff and start the observer. The server dry run admitted the
        read-only plan with one CPU and 2 GiB. It uses the prior verified reader digest.
  - [x] Verify the live West survey journal during the November 29 East backup. Two reads
        matched the same SHA-256. A full parse found 55 products, including one recorded
        failure. The writer was still copying its first set of 138,063 bulk files. Keep the
        separate East readback open. See the
        [journal parse and copy stage](tmp/tasks/dev/east-artifact-stage-0548-20261129-3jJO7XzD/README.md).
  - [x] Verify that the original East writer reached receipt reconciliation. It finished the
        first bulk copy and source checksum pass. Its second copy was running. The original Job
        still needs to publish its receipt before independent readback. See the
        [native Job and copy stage](tmp/tasks/dev/east-dagster-reconcile-20261129-YJfBXeQs/README.md).
  - [x] Verify that the original East writer began the destination checksum pass. The rclone
        read counter increased by 2.60 GB in 79 seconds. See the
        [destination checksum check](tmp/tasks/dev/central-redirect-recheck-20261129-uzrGVv8Q/east-writer.md).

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
  - The first isolated undistortion reached its 12-minute time limit. The full retry retained
    one CPU, 2 GiB and the original read-only claim. Kubernetes evicted it after its temporary
    output exceeded 3 GiB. The next retry completed with a 6 GiB scratch budget. See the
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
  - [x] Verify the held CASPAR Jobs and replacement boundary. All four original specs and both
        approved image lists still match. The qualified candidate claim remains Bound. A server
        dry run rejected changing the image on a suspended Job because its Pod template is
        immutable. A new Job needs the approved model and image-list binding. See the
        [live holds and dry run](tmp/tasks/dev/caspar-hold-recheck-20261129-0RPQck/README.md).
        The 20:08 UTC check matched all four held specifications and both claim UIDs. Both
        claims remain Bound, and the held Jobs own no Pods. See the
        [native hold check](tmp/tasks/dev/caspar-stale-wait-2007-20261129-qU9CF8sV/verified.json).

- [/] SKIP: Further reception evidence is needed to assign the cause of 706 historical
  positions absent from searched gateway frames. The timing contains repeated five-minute
  spacing, with 696 positions before October 22 and ten afterward. New CRC-invalid capture
  supports future diagnosis but cannot recover previously discarded frames. Keep RF,
  transmission and gateway forwarding causes separate. The seven authenticated historical
  application omissions remain preserved without backfill. See the
  [timing and limits](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- [/] SKIP: Diagnose four November 26 scheduled Job deadlines from platform logs. Three 07:05
  UTC Jobs ran on Haosu-09 with cached images. Their Pods share a taint eviction cancellation
  at 07:10:09. The 07:00 bridge Job on `k8s-gpu-1.ucsc.edu` spent nearly its entire deadline
  waiting for image pulls. All four schedules later passed. Get kubelet and runtime logs for
  both nodes from 06:59 to 07:12 UTC. The outage and bridge freshness notification records are
  available. See the
  [deadline and delivery audit](tmp/tasks/dev/replica1-replay-0711-20261125-MxMMaO/README.md).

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

- [x] Reduce Map sensor ingestion requests after measuring seven days of use. The two replicas
      reserve one fewer CPU and 1 GiB less memory. All rollout samples had two ready endpoints
      or more, and PostgreSQL confirmed live ChirpStack writes. See the
      [usage and rollout checks](tmp/tasks/dev/service-resource-review-2012-20261129-F87QkDGs/README.md).
      The next 49 minutes had 262 accepted uplinks and the same PostgreSQL count. Both Pods
      kept their identities and recorded no new CPU throttling after the initial check. See the
      [traffic and counter follow-up](tmp/tasks/dev/sensor-ingestion-postrollout-2105-20261129-iDDhokjM/README.md).

- [/] Reduce Qdrant requests on its next coordinated restart. The live template holds 800
  millicores and 1,280 MiB. The original Pod and Bound claim remain in use. The observer checks
  the December 1 02:00 UTC restart, verifies both services, and restores the original update
  strategy after the replacement passes. See the
  [resource and restart checks](tmp/tasks/dev/resource-audit-2037-20261129-rPnoDkYx/README.md).
  An East-only restore at the staged budget matched the exact snapshot checksum and all 19,923
  points. Peak memory was 576.5 MiB, and two vector searches matched. See the
  [data restore check](tmp/tasks/dev/qdrant-east-budget-2056-20261129-nmvCWUUT/README.md).

- [x] Reduce anonymous readings API requests after measuring four days of use. Both replicas
      now request 850 millicores and 1,728 MiB each. The rollout preserved both limits, and the
      public measurements and fixed temperature sample matched. See the
      [usage and rollout checks](tmp/tasks/dev/readings-api-requests-1938-20261129/README.md).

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

- [x] Isolate sorted-ODM registration tests from live S3 raster reads. The affected tests now
      supply an offline spatial resolver. All 44 focused cases pass with the production adapter
      blocked. See the
      [reproduction and validation](tmp/tasks/dev/sorted-odm-live-test-0343-20261129-GAEGZZgk/README.md).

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
  The November 29 recheck gives 164.96% for four lifetimes and 40.69% for the current
  container. The project account still cannot patch the portal. See the
  [current RSS comparison](tmp/tasks/dev/thingsboard-transport-0149-20261129-khxtFeKY/kafka-portal-summary.json).
  The 03:53 UTC check on November 29 gave 122.35% for three lifetimes and 40.68% for the active
  container. The sum is below the portal source's 150% limit. The permanent correction still
  needs NRP deployment. See the
  [RSS window and separate broker warning](tmp/tasks/dev/kafka-portal-window-0353-20261129-3m8YMTWl/README.md).
  At 08:05 UTC, all three monitoring routes returned 122.49% for the three lifetimes. The
  active container used 40.82% to 40.83% of its 3 GiB request by the same median. All three
  broker cgroups recorded zero memory limit hits and OOM events. See the
  [current RSS and broker checks](tmp/tasks/dev/purpleair-delivery-0800-20261129-UXkK3oTQ/README.md).
  At 15:19 UTC, all three monitoring routes gave about 81.9% for two container lifetimes and
  41.21% for the active container. The last retired sample ages out after 02:15 UTC on
  November 30. The permanent portal correction still needs NRP deployment. See the
  [current RSS and age-out check](tmp/tasks/dev/kafka-portal-1519-20261129-NRQW4D/README.md).

  At 22:59 UTC the portal formula gave 82.21% to 82.31%. The active container gave 41.27%. The
  reviewed patch applies byte for byte to the current upstream base. The isolated commit
  `8277f68f781d` passed the full upstream Go suite. NRP deployment remains open. See the
  [prepared commit and current replay](tmp/tasks/dev/purpleair-kafka-2250-20261129-xfjqNP2S/README.md).

- [x] Measure Kafka broker 1 memory during the November 29 warning window. Five warnings and
      six recoveries reached SMTP. The working set peaked at 80.02% of its 3 GiB limit.
      Excluding active file cache put 438 of 441 warning samples below 70% on each replica.
      Three samples lacked cache data. The broker recorded zero limit hits, OOMs, or restarts.
      See the
      [delivery audit and memory breakdown](tmp/tasks/dev/terminal-delivery-0917-20261129-D5OjpQsI/README.md).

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
  - [x] Verify the November 29 07:40, 07:50, and 08:00 UTC PurpleAir deliveries. InfluxDB and
        both ThingsBoard database copies matched all three source hashes. Kafka reported zero
        unavailable, under-replicated, or below-minimum-ISR partitions. Both replicas still saw
        12 slow Ceph operations and the same four down OSDs. See the
        [delivery and native broker checks](tmp/tasks/dev/purpleair-delivery-0800-20261129-UXkK3oTQ/README.md).
  - [x] Verify the November 29 22:30 through 22:50 UTC PurpleAir writes. InfluxDB and both
        ThingsBoard database copies matched all three source hashes and 25 fields per
        observation. All three Kafka brokers stayed Ready with zero unavailable,
        under-replicated, or below-minimum-ISR partitions. See the
        [delivery and broker checks](tmp/tasks/dev/purpleair-kafka-2250-20261129-xfjqNP2S/README.md).
  - [x] Verify the November 29 20:40 through 21:00 UTC PurpleAir writes. InfluxDB and both
        ThingsBoard database copies matched all three source hashes. Kafka reported zero
        unavailable, under-replicated, or below-minimum-ISR partitions. See the
        [delivery and broker checks](tmp/tasks/dev/purpleair-delivery-2100-20261129-mvhIBPWY/README.md).
  - [x] Account for all observations from the November 29 08:40 and 08:50 UTC PurpleAir Jobs.
        The first 08:50 Pod timed out on ThingsBoard. Its observation matched in InfluxDB and
        both ThingsBoard database copies. The retry delivered a newer observation. All three
        source hashes matched, and Kafka had zero partitions below minimum ISR at the
        follow-up. See the
        [native attempts and exact readback](tmp/tasks/dev/purpleair-delivery-0850-20261129-LvgRlFMI/README.md).
  - [x] Recheck Kafka partition health at 10:39 UTC. All three brokers were Ready, with zero
        unavailable, under-replicated, or below-minimum-ISR partitions. Both monitoring
        replicas still saw four down Ceph OSDs and slow operations. See the
        [native checks and standby measurements](tmp/tasks/dev/chirpstack-east-1030-20261129-0Jy0JBGE/kafka-and-sizing.md).
  - [x] Verify the 10:40, 10:50, and 11:00 UTC PurpleAir deliveries on November 29. InfluxDB
        and both ThingsBoard database copies matched all three source hashes. Kafka had zero
        unavailable, under-replicated, or below-minimum-ISR partitions. Both monitors still
        reported four down OSDs and slow operations. See the
        [independent reads and Kafka checks](tmp/tasks/dev/purpleair-delivery-1100-20261129-8KVtO4jB/README.md).

  - [x] Check the live Kafka rollout warning. Two ready brokers still use the preceding
        `OnDelete` template. The latest template adds one node exclusion. All three brokers run
        on other hosts, and Kafka reported zero unavailable, under-replicated, or
        below-minimum-ISR partitions. The shared monitoring owner can review alert handling for
        deliberate `OnDelete` changes. See the
        [native and rule checks](tmp/tasks/dev/kafka-rollout-alert-20261129-gWluDx/README.md).

  - [x] Verify the 14:10, 14:20, and 14:30 UTC PurpleAir deliveries on November 29. Each
        original Job completed. Independent reads matched all three source hashes in InfluxDB
        and both ThingsBoard database copies. All 25 ThingsBoard fields matched for each
        observation. See the
        [native Jobs and readback](tmp/tasks/dev/purpleair-delivery-1430-20261129-KVs8pM/README.md).

- [x] Qualify and deploy a 12 GiB memory budget for the East and Pacific TimescaleDB standbys.
      The native promotion fixture peaked at 5.74 GiB without OOM events. Both replacements
      caught up over TLS on their original claims and matched the same warm read. See the
      [promotion and rollout evidence](tmp/tasks/dev/database-sizing-0121-lACr1W/README.md).
  - [x] Compare seven-day database memory peaks with the four standby warnings. The
        CloudNativePG primary peaked at 9.23 GiB of working memory and 12.54 GiB of total
        memory. The operator uses one 16 GiB budget for all three instances. Both TimescaleDB
        standbys keep their qualified 12 GiB limit. Replica 1 still uses the earlier timer
        restart at 13:13 UTC. See the
        [memory and timer checks](tmp/tasks/dev/database-memory-7d-20261129-ub9rIh/README.md).

- [x] Qualify and apply a 10 GiB memory budget to the East and Pacific TimescaleDB standbys.
      The isolated promotion test peaked at 5.73 GiB with zero OOM events. Both replacements
      kept their original claims, resumed TLS replication, and matched the warm read. West kept
      both streaming receivers after the rollout. The standby requests fell by 4 GiB in total.
      See the
      [promotion and rollout checks](tmp/tasks/dev/tb-database-sizing-20261129-noxSrr4K/README.md).

- [/] Reduce the extra West ThingsBoard recovery copy's memory after its RBD pool recovers. The
  six-day total memory peak across both monitoring replicas was 3.03 GiB. Kubernetes accepted 8
  GiB requests and limits in a server dry run. The exact pool has 211 degraded placement
  groups. Keep the current copy streaming on its original claims. Recheck storage and
  replication before the resource change. See the
  [memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md).

- [x] Trace the legacy ThingsBoard MQTT hostname and verify the active listener. The legacy
      ingress points to the Service retired in September. The hostname timed out on TCP
      port 1883. The production load balancer returned an MQTT CONNACK, and its gateway points
      to two ready native MQTT endpoints. See the
      [live route comparison](tmp/tasks/dev/thingsboard-mqtt-route-20261129-POfsfn/README.md).

- [/] Identify clients that still use the legacy ThingsBoard MQTT hostname. Confirm the
  hostname's intended routing with its owner before changing public DNS or removing the
  ingress. The production LoadBalancer answers MQTT on port 1883. See the
  [live route comparison](tmp/tasks/dev/thingsboard-mqtt-route-20261129-POfsfn/README.md). No
  project checkout, live Pod specification, controller, ConfigMap, or Studio container command
  or environment referenced the legacy hostname. The hostname owner still needs to identify
  independently configured clients. See the
  [client inventory](tmp/tasks/dev/legacy-mqtt-inventory-2020-20261129-E10e7Ubk/README.md).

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

  On November 29 all ten Fullerton default TLS attempts timed out. All ten smaller-segment
  attempts passed. Four traces received the PostgreSQL SSL response but zero TLS bytes. The
  control host passed all 20 attempts. Keep the backup hold pending a platform trace. See the
  [paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md).

  In four more Fullerton traces, the client recorded TCP acknowledgments for all 1,536
  ClientHello bytes and received zero TLS bytes. Both PostgreSQL routes had the same result.
  The platform owner needs the server-side TLS and packet trace. See the
  [socket counters](tmp/tasks/dev/fullerton-cvat-tcp-acks-2029-20261129-hGEH3gEF/README.md).

  - [x] Reconcile the CVAT Redis hold in the live node review registry. The ConfigMap now
        matches Git. A standalone native reviewer matched the local report for all 48 due node
        entries and four due process entries. See the
        [registry and native checks](tmp/tasks/dev/node-registry-drift-0306-20261129-7kHkiPIE/README.md).
  - [x] Audit live hostname exclusions before the November 30 review. The live registry matched
        Git. All 46 checked workload definitions covered their source exclusions. The Dagster
        launcher and CVAT Redis also matched their profiles. Both monitoring replicas agreed
        that 29 of 51 distinct held hosts were Ready without a reported pressure, taint, or
        scheduling block in the query. Hold release still needs the original workload checks.
        See the
        [live placement audit](tmp/tasks/dev/node-exclusion-recheck-1410-20261129-NmsgiI1h/README.md).
  - [x] Reconcile the November 29 CronJob success records after retention removed more Jobs.
        Native Jobs explain 46 successes. Both monitoring replicas verify the expired Direct
        ODM Job. The weekly review still reports the archived manual run. Three unverified
        older successes belong to suspended schedules. The next weekly review is November 30 at
        16:00 UTC. See the
        [current ownership audit](tmp/tasks/dev/cron-ownership-0542-20261129-RMmUnFMk/README.md).
  - [/] Verify the November 30 16:00 UTC natural node review. The live registry predicts 48 due
    node entries and four due process entries. The active observer checks the exact scheduled
    Job, reviewer log, and unchanged success timestamp. See the
    [native observer](tmp/tasks/dev/weekly-node-review-20261130-XRSckxfQ/README.md).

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
  - The prior observer finished at 23:29 UTC on November 28. Both replicas and the public route
    held the timeout counter at 118 through 03:55 UTC on November 29. Both replicas also kept
    the write HTTP 500 counters flat. A new 24-hour observer uses the same standby container.
    The idle profile had zero writer groups. See the
    [gap review and live observer](tmp/tasks/dev/influx-observer-rearm-0355-20261129-RxR9UzYs/README.md).
  - At 06:07 UTC on November 29, six replication requests timed out. Both monitoring replicas
    recorded six HTTP 500 responses and 12 standby writer timeouts. Both saw two disk requests
    in flight and no completed writes across 90 seconds. Three writer profiles showed waits on
    the WAL mutex. Replication returned HTTP 204 afterward. The storage owner needs the RBD
    client and OSD records for that window. See the
    [writer, disk, and response evidence](tmp/tasks/dev/influx-wal-0607-20261129/README.md).
  - Bind the standby timeout to its exact southeast RBD image. Both replicas show 90 seconds
    without a completed image write. The next reported 27 writes averaged 8.84 seconds. The
    three largest OSD write delays occurred on `sdmz-dtn.sox.net`. The storage owner still
    needs the acting placement groups and operation logs. See the
    [RBD client, image, and OSD evidence](tmp/tasks/dev/influx-rbd-binding-0643-20261129-24lmA7mr/README.md).
  - The same standby image stalled again at 06:46 UTC. Both replicas recorded five HTTP 500
    writes and nine internal timeouts. They saw 75 seconds without an image write completion.
    The next 16 writes averaged 10.53 seconds. Replication returned HTTP 204, and the two
    databases matched 311 rows across the incident window. See the
    [recurrence and data comparison](tmp/tasks/dev/influx-standby-recurrence-0646-20261129-DqaK3ufQ/README.md).
  - [x] Compare both InfluxDB copies across the November 29 standby timeout window. Both
        returned 509 rows across 46 measurements in `ihv` from 06:04 to 06:12 UTC. The
        timestamp, type, tag, field, and value checks matched. See the
        [native database comparison](tmp/tasks/dev/influx-standby-readback-0638-20261129-vXMRtHFK/README.md).
  - [x] Check standby recovery from 06:59 to 10:58 UTC on November 29. Both replicas recorded
        no new writer timeouts or write HTTP 500 responses and counted 3,516 completed disk
        writes. Replication returned HTTP 204. The observer still samples the same standby. See
        the
        [replica and primary checks](tmp/tasks/dev/influx-stability-1053-20261129-5tCag9xK/README.md).
  - [x] Check standby recovery from 10:58 to 14:25 UTC on November 29. Both replicas recorded
        zero new writer timeouts or HTTP 500 writes and counted 3,111 completed RBD writes.
        Replication returned HTTP 204. The storage owner still needs the earlier RBD client and
        OSD operation records. See the
        [extended standby check](tmp/tasks/dev/influx-stability-1425-20261129-IorsDoa8/README.md).

  - [x] Trace the November 29 15:17 UTC InfluxDB replication timeouts. Both replicas recorded
        four writer timeouts and two HTTP 500 responses. Three profiles caught a writer in WAL
        functions. The longest sampled gap between disk completions was 15 seconds. Replication
        returned HTTP 204. Both copies matched all 463 rows in the incident window. See the
        [writer, disk, and data checks](tmp/tasks/dev/influx-standby-recurrence-1517-20261129-omqUCE/README.md).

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
  [restart controls](tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/kueue-pressure.md). Both
  replicas recorded Deployment generation 10 throughout the outage. The same ReplicaSet
  replaced its USRA manager with a Pod on Haosu-20 at 12:07:28 UTC. The first zero-availability
  sample followed within 48 seconds. Include the replaced Pod UID in the platform log request.
  See the
  [rollout and Pod history](tmp/tasks/dev/kueue-rollout-history-20261129-vYP176/README.md).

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
  - On November 29 at 07:19:22 UTC, another main proxy OOM kill coincided with one failed
    scrape on each replica. Both saw the replacement Pod's restart count rise from 14 to 15.
    The project account still cannot patch the shared Deployment. See the
    [paired scrape and proxy history](tmp/tasks/dev/east-audit-0731-20261129-CT6TjNEm/scheduled-0731/README.md).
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
  - [x] Explain the November 29 05:25 UTC alert difference. All three routes matched at 60 of
        61 sample times. Replica 0 cleared two Weather.gov warnings one evaluation later than
        replica 1. Both exporters stayed up. SMTP accepted one failure and one recovery for the
        older failed Job and its scheduled recovery. See the
        [scrape, rule, and delivery checks](tmp/tasks/dev/prometheus-continuity-0554-20261129-sL1kxUM4/README.md).
  - [x] Trace the 10:31 East backup visibility delay and two earlier proxy OOM kills. Both
        replicas first sampled the backup on their next successful scrape. The 09:42 and 09:44
        UTC failures preserved all four database memory alert timers and produced zero
        underutilization notifications. See the
        [scrape timing and alert continuity](tmp/tasks/dev/east-backup-scrape-1047-20261129-jQeq0pne/README.md).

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

  The November 29 check found no later nonzero Xid samples for either target GPU. Both replicas
  reported the host Ready and all eight GPUs requested. The live registry still excludes this
  host for Splat GPU work. Keep the hold pending native checks of both GPUs and their NVLink
  topology. See the
  [72-hour fault and current capacity checks](tmp/tasks/dev/splat-gpu-recheck-0552-20261129-K8vUh803/README.md).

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
      On November 29, Helm rollback revisions, TimescaleDB handoffs, a PostGIS revision, and a
      suspended ODM schedule still held the cleanup. The legacy node-review ConfigMap still had
      zero readable references. Argo and PodTemplate access remains incomplete. See the
      [live dependency recheck](tmp/tasks/dev/retained-configmaps-20261129-dDkRSY/README.md).

- [/] SKIP: Wait for a separately approved 2026 direct ODM recovery journal. The live queue
  contains only the completed September 25 journal. Its four plan hashes match, and all four
  public rasters and both index tiles per area pass readback. Keep the December 2025 H4 work
  deferred under its [Map task](map/TODO.md). Preserve the historical approval and snapshot.
  Qualify new recovery plans for native bytes, geometry, coverage and exclusive publication.
  See the [maintained recovery owner](ingestion/README.md#publish-verified-recovery-cogs) and
  [live queue and tile checks](tmp/tasks/dev/recovery-journal-audit-1340-20261126-RVK5LF/README.md).
  The November 29 West claim check found the same journal hash and four completed products. See
  the
  [current queue check](tmp/tasks/dev/west-audit-1411-20261129-nzQsqQ/README.md#direct-odm-recovery-queue).
