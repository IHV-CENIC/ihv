# Dagster rollout for the align-script hold, December 15

We roll out a new `ihv-map-dagster` image, so the review-action stage writes the align script
from `a379c36c`. That script holds byte-identical duplicates in `IHV-UPLOAD-HOLD/align/`, and
it deletes no media. We approved this rollout at about 06:10 UTC on December 15.

## Steps

1. [/] Build `dagster` in CI from main. The live pin `5de23696` came from `13770b1a`.
2. [ ] Run a smoke Job that loads `ingestion.dagster.dagster_defs` and renders one align
       script.
3. [ ] Pin the digest in `ingestion/deploy/runtime-images.env`, run `kubectl diff` on the
       render, and apply it.
4. [ ] Confirm that the webserver and the daemon are ready and that the sensors run.

## What else the image carries

Since `13770b1a`, 14 commits changed `ingestion/`. Besides `a379c36c`, these reach live
behavior: the split of the scheduling wait from the run deadline of Splat Jobs (`eb087ecb`) and
the Splat video frame and projection changes. The new ground-patch stage modules have no
Dagster wiring, because `b212fddf` parked that wiring outside main.

## Constraints

- Both Deployments use the `Recreate` strategy, so the webserver and the daemon stop for about
  one minute. A run Pod keeps running, because each run has its own Job.
- West CephFS has stalled since about 02:00 UTC on December 15. Two run Pods wait on
  `map-dagster-data-west-v1`. The webserver and the daemon mount no Ceph volume, so the rollout
  does not depend on Ceph.
