# Frontend image pull recheck

Rechecked on 2026-09-23 for `hcc-nrp-shor-c5905.unl.edu` in `ihv-cenic`.

## Result

Keep the frontend Deployment's required node exclusion. The node did not run a new image pull
during this check. The probe stayed unschedulable. This result does not explain the September
22 pull failure or prove that the node can now fetch the image.

The live frontend remains ready at 1/1 on `nautilusg01.sci.cwru.edu`. Its current image is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-frontend@sha256:0ed3546948d871379e8f147fd1ea35a98100d2e308f92ac70fcf5bf4889a1fe2`.
The Deployment still excludes `hcc-nrp-shor-c5905.unl.edu`.

## Probe

I made a small standalone Pod with that exact image digest, the Deployment's registry secret,
and `imagePullPolicy: Always`. A hostname selector targeted only the affected node. The initial
Pod stayed `Pending` with `PodScheduled=False`. The scheduler listed tainted and unschedulable
nodes in its aggregate message. It did not name the rule for this one node.

I removed that Pod and retried with tolerations for `nautilus.io/issue`,
`node.kubernetes.io/not-ready`, and `node.kubernetes.io/unreachable`. The second Pod also
stayed `Pending` with `PodScheduled=False` and reason `Unschedulable`. It had no assigned node
or container status. I then deleted it. The first attempt to set `nodeName` failed admission.
The cluster requires a selector or affinity for this kind of Pod.

A fresh NodeMetrics response named the node and showed current CPU and memory use. The metric
does not show node taints, cordon state, or image pull health. This account cannot read Node
objects. The saved September 22 frontend Pod had `ImagePullBackOff` with a `context canceled`
pull error. The later start on another node only showed recovery.

A later Prometheus query showed that the node is Ready and not cordoned. It has a
`nautilus.io/reservation=nrp:NoSchedule` taint. The probe lacked that reservation toleration,
so this taint explains its scheduling failure. A historical query at the September 22 Pod start
found no such taint. The reservation does not explain the earlier image pull failure. The query
results are in `tmp/boundary-queue-fix-20260922/frontend-node-scheduling-20260923.json`.

At 10:02 UTC on September 24, fresh node metrics still showed `Ready=true`, `unschedulable=0`,
and `nautilus.io/reservation=nrp:NoSchedule`. No new probe could schedule without tolerating
that owner's reservation. The Deployment exclusion remains in place. The query response is in
`tmp/postgis-retry-20260924/frontend-node-recheck.json`.

The local probe manifest and earlier Pod snapshot are in `tmp/boundary-queue-fix-20260922/`.
This check changed no Deployment setting and left no probe Pod running.

## Closeout and regular audit

The reservation was still present at the September 24 follow-up. The requested recheck is
complete, and the frontend Deployment exclusion remains. During a regular node-exclusion audit
after the reservation ends, repeat the selector-bound probe with the current immutable frontend
digest and `imagePullPolicy: Always`. Record pull events, container image ID, and the result on
this node. Remove the exclusion only after that direct pull and a live frontend health check
pass there.
