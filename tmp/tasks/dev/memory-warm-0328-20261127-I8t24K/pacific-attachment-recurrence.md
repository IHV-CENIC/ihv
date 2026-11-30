# Pacific attachment warnings after the exporter failures

Both Pacific attachment alerts returned to firing after the 03:46 UTC
kube-state-metrics proxy OOM kill. Both alerts returned on replica 1 at
04:02:52 UTC and on replica 0 at 04:03:22 UTC. The 03:28 UTC proxy
failure also reset both alert timers on both replicas.

Every returned attachment sample showed the same two volumes attached.
Both replicas recorded five incomplete Pacific placement groups and no
mount-capacity samples for either claim. No Running or Pending project
Pod used either claim at 04:09 UTC.

Both delivery histories returned zero rows in the window from 03:20 UTC
to 04:08 UTC. No new attachment delivery was recorded. Keep the
original shared-media claim and the mirror schedule holds until a
mount and independent readback pass.

- [Replica inputs and alert history](pacific-after-exporter-gap.json)
- [Both delivery histories](pacific-delivery-after-exporter-gap.json)
- [Native consumer check](pacific-consumers-0409.json)
