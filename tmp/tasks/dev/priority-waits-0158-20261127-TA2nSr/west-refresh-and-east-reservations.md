# West refresh and East reader reservations

The scheduled West refresh reached Complete at 03:38:31 UTC on November 27. The original Job
UID was `e3056f12-038a-4a32-8d5c-ce6ca0314af8`. Its copy and lease-release containers both
exited successfully. The CronJob recorded the same completion as its latest successful run. The
sorted-media pass checked 242,896 entries and found nothing to transfer.

At 03:50 UTC the same East seed writer held all five first-round reports. Its proof output
increased from 15,218,936 bytes at 03:20 to 19,577,827 bytes. The process was waiting for a
CephFS metadata request in the later sample. Its finish marker remained absent.

The five original readers still reserved 10 CPU cores, 10 GiB of memory, and 10 GiB of local
ephemeral storage. Both Prometheus replicas sampled every reader for the 30 minutes ending at
03:51:58 UTC. Each peaked below 1 millicore and 48 MiB of working memory. All five Pods still
wait for another round or the writer's finish marker. The existing independent readback
observer remains active.

- [West Job and schedule receipt](west-refresh-terminal.json) and
  [copy log](west-refresh-final.log)
- [East writer check](east-writer-0350.json) and
  [both replicas' samples](east-reader-metrics-0352.json)
- [Original reader requests](../priority-waits-0239-20261127-gljmFf/readers.json)
