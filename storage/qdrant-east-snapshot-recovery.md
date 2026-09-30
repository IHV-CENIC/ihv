# Qdrant East snapshot and restore

The [daily copy](k8s/qdrant-snapshot-east.yaml) stores full Qdrant snapshots on a 5 GiB
`rook-cephfs-east` claim. A West compute Job calls the source API. It does not mount the West
RBD claim. The source can keep accepting writes if the East copy fails. The Job checks the
Qdrant SHA-256 digest and byte count before it publishes a receipt and `latest-success`. It
keeps seven verified East snapshots. It removes its temporary source snapshot after each
attempt. A killed Job can leave a source snapshot, which an operator must inspect.

The September 30 first Job, `qdrant-snapshot-east-first-20260930`, completed. It copied
`full-snapshot-2026-09-30-18-15-20.snapshot` (204,856,320 bytes). The verified SHA-256 was
`d7ec679d1d10148c818e432c0dc7cdae86d1d351f86c2f0f642168ea2d739384`. The East claim UID is
`3b98f303-dd2d-49eb-9f63-7fc6bb48c2df`. The copy Pod ran on `nrp-01.laccd.edu` in `us-west`.
The source Qdrant Pod ran on Central compute while its claim remained on West RBD. West compute
preference for the source remains open.

A repeat Job used the enabled schedule template and copied
`full-snapshot-2026-09-30-18-19-24.snapshot`. Its verified SHA-256 was
`87b57094c5fec2c3e3428478d65af7bdd54da42d7b4d05ed61e70fae0063f7b2`. The repeat East-only
restore ran on `gpu-16.nrp.mghpcc.org`. It returned the same collection, alias list, point
count, and indexed vector count. The source snapshot list was empty after the Job and cleanup
of the first manual snapshot.

For each source collection, the Job records the point count before it starts the snapshot.
Writes can change the count during the snapshot. The receipt verifies the copied bytes with the
Qdrant checksum. It has no alias or search result.

The [restore drill Pod](k8s/qdrant-snapshot-east-restore-drill.yaml) ran on
`gpu-11.nrp.mghpcc.org` in `us-east`. It mounted only the East claim, without a service account
token or West credentials. Its init container checked the receipt and SHA-256. Qdrant v1.19.0
restored the full snapshot to disposable local storage. Both instances had one `ihv_chunks`
collection and no aliases. Each had 18,602 points and 16,800 indexed vectors. Their payload
indexes and 100 sampled IDs matched. A 768-value vector had the same SHA-256 on both. A
five-result vector query returned the same IDs in the same order. This proves an East-only
restore and sampled search parity at this snapshot. It does not prove source fencing,
production routing, or a live regional outage.

## Repeat the readback

1. Check that the copy Job succeeded and `latest-success` names a retained snapshot.
2. Delete any earlier disposable restore Pod.
3. Apply `storage/k8s/qdrant-snapshot-east-restore-drill.yaml`.
4. Wait for the Pod to become Ready. Check the init container log for the checksum result.
5. Inspect the restored collections, aliases, counts, and a vector query.
6. Delete the disposable restore Pod after the test.

Run these commands from the repository root:

```sh
kubectl -n ihv-cenic get job -l app.kubernetes.io/name=qdrant-snapshot-east
kubectl -n ihv-cenic delete pod qdrant-snapshot-east-restore-drill --ignore-not-found
kubectl apply -f storage/k8s/qdrant-snapshot-east-restore-drill.yaml
kubectl -n ihv-cenic wait --for=condition=Ready pod/qdrant-snapshot-east-restore-drill --timeout=300s
kubectl -n ihv-cenic logs pod/qdrant-snapshot-east-restore-drill -c check-east-copy
kubectl -n ihv-cenic port-forward pod/qdrant-snapshot-east-restore-drill 16333:6333
```

The last command keeps running while the local Qdrant API is inspected. Use a second shell to
query `http://127.0.0.1:16333/collections` and `/aliases`. Compare with the current source only
when it is available. Account for writes since the snapshot. Delete the Pod after the check. Do
not route application writes to the drill Pod. Production failover needs an exclusive writer
fence, a durable restored claim, and a controlled Service handoff.

The full snapshot includes aliases. Qdrant documents same-version or next-minor restore
compatibility in its [snapshot guide](https://qdrant.tech/documentation/operations/snapshots/).
Keep the restore image at the tested v1.19.0 until another version passes a restore drill.
