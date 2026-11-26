# NRP Job admission and resource use

On November 26, 2026, `job.nrp-nautilus.io` denied a server dry run of the Central alert-audit
reader. The reader requests one CPU and 256 MiB of memory. The webhook reported low resource
use for the submitting account and linked to its portal. This denial blocks native verification
of the backups and several other pending Jobs. The separate November 25 webhook outage returned
HTTP 503.

The two project namespaces had 61 active Pods with a matching NRP username annotation. Both
named Prometheus replicas supplied at least 55 one-minute samples for 60 of those Pods. The
comparison divided measured CPU rate and memory working set by the live requests.

Fifteen Pods requested more than one CPU or 2 GiB. Both replicas showed that 11 used less than
20% of requested CPU on average. Three used less than 20% of requested memory. These samples
identify candidates for review. The portal violation list and evaluation window still need
confirmation. See the
[NRP cluster policy](https://nrp.ai/documentation/userdocs/start/policies/).

The East seed shows why the current idle period cannot set resources for the whole Job. Its
writer peaked at 1.085 CPU cores earlier in the run and has yet to merge the checksum reports.
West reader slot 0 reached about two cores. An East reader peaked at 1.060 cores. Four readers
reached over 90% of the 2 GiB request in working-set samples.

All six Pods had zero sampled memory limit events. Keep the active seed and its independent
readback in progress.

Use the [NRP account portal](https://nrp.ai/userinfo/) to match the exact Pods before changing
requests. Test any new worker sizing with the complete copy, proof merge, and independent
readback. Repeat the exact native reader dry run to verify admission recovery.

- [Pod and replica comparison](../../../tmp/tasks/dev/nrp-admission-account-1533-20261126-cdH2f4/comparison.json)
- [Full seed sample and summary](../../../tmp/tasks/dev/nrp-admission-account-1533-20261126-cdH2f4/summary.json)
