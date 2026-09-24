# Dagster startup stall on the Fullerton node

Investigated on 2026-09-23. The September 22 rollout put both Dagster services on
`nautilus-it-gpu06.fullerton.edu`. Their processes started but did not become ready. A restart
on other nodes restored service. The saved webserver Pod was `Running`, unready, and had zero
restarts.

## Reproduction

I started an isolated webserver Pod on the Fullerton node with the original immutable Dagster
image. It had the same command, instance ConfigMap, database secret, service account, and
probes as the Deployment. A comparison Pod used the same settings on `rci-nrp-cpu-04.sdsu.edu`.
Neither probe joined the production Service.

The comparison opened port 3000 and became ready in about 26 seconds. The Fullerton Pod stayed
unready for over three minutes with no startup log. A second Fullerton Pod did the same. Its
Python stack showed the main thread inside `psycopg2.connect()` while Dagster created Postgres
run storage. Its only open TCP socket reached the `map-postgis` Service on port 5432. A fresh
query from that same Pod finished in 0.238 seconds. Twenty more new connections from the Pod
each finished in 0.168 to 0.246 seconds. These checks show an intermittent connection attempt,
not a persistent loss of database access.

I then set `PGCONNECT_TIMEOUT=5` in a third isolated Pod on the Fullerton node. Its first
database connection expired after five seconds. Dagster logged a retry, opened port 3000, and
became ready in about 19 seconds. The probe used the original image digest. I deleted all
diagnostic Pods after collecting logs. Evidence is in
`tmp/boundary-queue-fix-20260922/dagster-startup-*-20260923.*`.

## Diagnosis and repair

The reproduced stall is an unbounded Postgres connection during Dagster instance creation. The
timeout lets Dagster's existing retry handle a failed connection attempt. The evidence does not
identify why the Fullerton node's first connection hung. It also cannot prove that the
September 22 process waited at the same instruction, since its stack was not saved. The
reproduction matches its node, image, and readiness symptom.

Set `PGCONNECT_TIMEOUT=5` for the webserver, daemon, and future Dagster run Pods. The manifest
test checks all three paths. A new Pod on the affected node proved the timeout and retry
behavior before the production rollout.

## Live verification

The full repository gate passed after the manifest change: 4,208 main tests and 148 Dagster
tests, with five skips. I patched the live instance ConfigMap with only the new launcher
environment entry. I then rolled out the webserver and daemon one at a time. Both Deployments
reached 1/1 ready with `PGCONNECT_TIMEOUT=5`. The webserver returned HTTP 200 from
`/server_info` and `/healthz`. The daemon resumed schedule and sensor work. The live run
launcher config matches the source config when environment entry order is ignored. No
diagnostic Pod remains.
