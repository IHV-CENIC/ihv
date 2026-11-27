# Regional backup and terminal alert audit at 04:33 UTC

Kubernetes marked the West, Central, and East alert-audit backups complete
at 04:11:11, 04:21:21, and 04:31:23 UTC on November 27. Both named
Prometheus replicas and the public endpoint matched all three native
completion times and Job conditions at 04:33:40 UTC. An independent
East reader verified both private object versions and the two table
fingerprints in the receipt. It made zero S3 writes. CVAT returned
HTTP 200.

All three Prometheus endpoints reported the same 67 firing batch alerts
at 04:31 UTC. Each one matched a native failed Job and the bridge's
saved UID acknowledgment. The bridge had zero pending terminal
deliveries. The delivery histories matched one accepted failure email
for each of those Jobs and both Jobs that aged out since the 02:04 UTC
audit. Neither retired UID has a new delivery. Both acknowledgments
remain in the bridge state.

The last failure samples for the retired alerts aged out by 03:53:09
UTC. Kubernetes returned neither Job. West retains two verified private
Job captures per UID. Both named replicas recovered both original Pod
UIDs from the November 20 owner and termination samples. The exact West,
Central, and East version searches found zero execution streams for
those Pod UIDs. Preserve the captures and keep the original logs open
for retained evidence.

- [East schedule and readback](east/east-readback.json) and
  [three regional completion checks](regional-monitoring-comparison.json)
- [Native alert audit](audit.json), [delivery history](delivery.json), and
  [retired acknowledgments](retired-acknowledgments.json)
- [Last failure samples](retired-metrics.json),
  [private Job capture versions](retired-archives.json), and
  [historical Pod identities](retired-pod-history.json)
- [West Pod versions](west-all-version-search.json),
  [Central Pod versions](central-all-version-search.json), and
  [East Pod versions](east-all-version-search.json)
