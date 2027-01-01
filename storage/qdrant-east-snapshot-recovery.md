# Qdrant East snapshot and restore

The [daily copy](k8s/qdrant-snapshot-east.yaml) stores full Qdrant snapshots on a 5 GiB
`rook-cephfs-east` claim. A West compute Job calls the source API. It does not mount the West
RBD claim. The source can keep accepting writes if the East copy fails. The Job checks the
Qdrant SHA-256 digest and byte count before it publishes a receipt and `latest-success`. It
keeps seven verified East snapshots. It removes its temporary source snapshot after each
attempt. The Job retries a failed Pod up to two times, and each attempt takes a snapshot with a
new name. A failure after the prune can push out one older snapshot. A killed Pod can leave a
source snapshot, which we must inspect.

The September 30 first Job, `qdrant-snapshot-east-first-20260930`, completed. It copied
`full-snapshot-2026-09-30-18-15-20.snapshot` (204,856,320 bytes). The verified SHA-256 was
`d7ec679d1d10148c818e432c0dc7cdae86d1d351f86c2f0f642168ea2d739384`. The East claim UID is
`3b98f303-dd2d-49eb-9f63-7fc6bb48c2df`. The copy Pod ran on `nrp-01.laccd.edu` in `us-west`.
The source Qdrant Pod first ran on Central compute while its claim remained on West RBD.

A repeat Job used the enabled schedule template and copied
`full-snapshot-2026-09-30-18-19-24.snapshot`. Its verified SHA-256 was
`87b57094c5fec2c3e3428478d65af7bdd54da42d7b4d05ed61e70fae0063f7b2`. The repeat East-only
restore ran on `gpu-16.nrp.mghpcc.org`. It returned the same collection, alias list, point
count, and indexed vector count. The source snapshot list was empty after the Job and cleanup
of the first manual snapshot.

For each source collection, the Job records the point count before it starts the snapshot.
Writes can change the count during the snapshot. The receipt verifies the copied bytes with the
Qdrant checksum. It has no alias or search result.

The [restore drill Pod](k8s/qdrant-snapshot-east-restore-drill/) ran on `gpu-11.nrp.mghpcc.org`
in `us-east`. It mounted only the East claim, without a service account token or West
credentials. Its init container checked the receipt and SHA-256. Qdrant v1.19.0 restored the
full snapshot to disposable local storage. Both instances had one `ihv_chunks` collection and
no aliases. Each had 18,602 points and 16,800 indexed vectors. Their payload indexes and 100
sampled IDs matched. A 768-value vector had the same SHA-256 on both. A five-result vector
query returned the same IDs in the same order. This proves an East-only restore and sampled
search parity at this snapshot. It does not prove source fencing, production routing, or a live
regional outage.

At 18:39 UTC, the West Qdrant Service had zero EndpointSlice endpoints while its source
StatefulSet was stopped. A fresh East restore ran on `pas.jack.net.internet2.edu`. It read
18,602 points and returned the same five query IDs. The restore had no West PVC or source
credentials. This proves snapshot reads during source unavailability. It does not prove a
physical regional outage or production application routing.

The `qdrant-restart-west-pair-20260930` Job stopped MCP and Qdrant, waited five minutes for the
claims, and started Qdrant before MCP. Both returned Ready on `k8s-gpu-6.ucsc.edu`, a verified
`us-west` node, at 18:44 UTC. Their original claims kept UIDs
`9804c4d6-89c5-44f9-9310-aea263b56e45` and `3b9aa548-bc1b-4ac3-8f1d-3dd4ecc9c3fa`. Qdrant
returned a green 18,602-point collection. Authenticated MCP `/health` and `/search` requests
returned HTTP 200. The search returned three results. The restart Job verified that both Pods
were Ready on the same node. The East drill Pod was removed after the test.

The revised `qdrant-restart-marker-20260930` Job also completed. It cleared its ownership
marker and returned both Pods Ready on `fiona8.ucsc.edu`, a live verified `us-west` node. The
source collection remained green with 18,602 points and 16,800 indexed vectors. Authenticated
MCP `/health` and `/search` each returned HTTP 200; the search returned three results. The
Job's `podReplacementPolicy: Failed` was accepted by the cluster for future interrupted runs.
The interruption paths were tested with a fake Kubernetes API, not by killing this live Job.

## October 9 durable East staging

A new 10 GiB `rook-ceph-block-east` claim, `qdrant-recovery-east-v1`, retains the verified
October 9 snapshot. Its UID is `1828baf7-d748-426c-b326-4291b63369fc`. Complete bootstrap
readback matches every West vector and payload for 18,587 points. Configuration, aliases,
payload indexes, and the saved vector query also match.

A normal Pod replacement starts from that claim without another snapshot restore. Count,
metadata, 100 complete points, and the saved query match. The complete restart scan exceeds its
90-second client limit. Complete restart parity and production handoff remain open. See the
[durable staging record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/qdrant-east-durable-staging-2026-10-09.md).

Preserve the new claim. Start existing storage without snapshot arguments or snapshot init
containers. Do not run the snapshot bootstrap against this nonempty claim. Check the claim UID,
image, and East placement before reuse. The retained copy has no ongoing replication. Account
for later West writes before a handoff.

## Repeat the readback

1. Check that the copy Job succeeded and `latest-success` names a retained snapshot.
2. Delete any earlier disposable restore Pod.
3. Apply the folder `storage/k8s/qdrant-snapshot-east-restore-drill/`.
4. Use one 60-second readiness check. Check the init container log for the checksum result.
5. Inspect the restored collections, aliases, counts, and a vector query.
6. Delete the disposable restore Pod after the test.

Run these commands from the repository root:

```sh
kubectl -n ihv-cenic get job -l app.kubernetes.io/name=qdrant-snapshot-east
kubectl -n ihv-cenic delete pod qdrant-snapshot-east-restore-drill --ignore-not-found
python3 -m k8s.dev.apply_committed apply storage/k8s/qdrant-snapshot-east-restore-drill
kubectl -n ihv-cenic wait --for=condition=Ready pod/qdrant-snapshot-east-restore-drill --timeout=60s
kubectl -n ihv-cenic logs pod/qdrant-snapshot-east-restore-drill -c check-east-copy
kubectl -n ihv-cenic port-forward pod/qdrant-snapshot-east-restore-drill 16333:6333
```

A readiness timeout does not prove failure. Preserve the same Pod UID and inspect its state
once after other work. Do not create a duplicate restore.

The last command keeps running while the local Qdrant API is inspected. Use a second shell to
query `http://127.0.0.1:16333/collections` and `/aliases`. Compare with the current source only
when it is available. Account for writes since the snapshot. Delete the Pod after the check. Do
not route application writes to the drill Pod. Production failover needs an exclusive writer
fence, a durable restored claim, and a controlled Service handoff.

The full snapshot includes aliases. Qdrant documents same-version or next-minor restore
compatibility in its [snapshot guide](https://qdrant.tech/documentation/operations/snapshots/).
Keep the restore image at the tested v1.19.0 until another version passes a restore drill.

## Co-located restart verification

Use a scanner in the same recovery Pod to remove a cross-region HTTP hop. Start the retained
claim normally. Do not restore a snapshot over it. Give the scanner no claim, credential, or
API-token mount. Keep its labels outside the production Service selector.

Use loopback only. Disable HTTP proxies and redirect following. Bind the expected point count,
complete canonical hashes, metadata, saved query, and target Pod UID. Require every point's
vector and payload. Use fixed 64-point pages and a 480-second execution deadline. Bound startup
within that same deadline. Require native exit zero and complete proof before acceptance.

Use normal UID and resource-version guarded deletion after the scan. Allow 120 seconds for
shutdown. Record the actual terminal result. Preserve the retained claim and source
controllers. A failed scan or nonzero stop keeps its gate open. See the
[co-located record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/qdrant-east-loopback-parity-2026-10-10.md).

Start the native namespace Pod watch with `resourceVersion=0`. Select only the owned Pod name.
It must report the original Pod UID before deletion. Use the observed resource version for the
guarded delete. Keep the watch connected until it reports termination and deletion.
`kubectl get` does not accept `--resource-version`. An expired replay does not prove shutdown.
