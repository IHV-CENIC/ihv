# Notebook checkpoint access closeout

The existing startup repair handles an unwritable checkpoint directory. It misses unreadable
contents and unwritable files inside a writable directory. The repair now checks directory
traversal and each existing file's read and write access.

The current UID copies accessible entries into a writable replacement. Inaccessible entries
remain intact in the original timestamped backup. Startup reports that backup path. The
original directory is renamed only after preparing the replacement. Failed publication restores
it. Unexpected copy errors stop startup before renaming the original. No elevated privilege,
claim replacement, source notebook edit, or deletion is required.

The startup interface remains `prepare_home(source, home)`. The packaged notebook still
refreshes atomically. Repeated launches retain new checkpoints and do not create another
backup. The immutable image passes native checks. The Sensor Data profile now uses that image.
Other profile settings remain unchanged.

## Validation and rollout

Focused tests cover the existing directory repair, fresh home, notebook refresh, unreadable
file, unreadable child directory, unreadable root, unwritable file, repeated launch,
publication rollback, and unexpected storage failure. Image-context tests retain the standalone
payload. All 24 initial focused checks pass. After the temporary-variable type correction, all
ten helper checks and the direct type check pass. The aggregate passes 4,904 main tests and 148
Dagster tests, with eight documented skips. Both final review axes pass. Final publication,
profile deployment, and native notebook acceptance pass. The tracker item is complete.

Owned files are the startup helper, its image tests, Notebook guide, Sensor Data profile image,
tracker, changelog, and this record. Preserve all other profiles, live user homes and
notebooks, CVAT work, and unrelated dirty files. Before-state and private evidence are under
`/tmp/ihv-checkpoint-closeout-20261010/`.

The first aggregate stops on shellcheck dialect warnings in the two earlier report scripts.
Explicit dialect comments resolve both warnings. Their executing bodies and immutable live
ConfigMaps remain unchanged. A later aggregate finds a reused temporary variable with two types
in the helper. A distinct local name resolves it. The final image build freezes that source.
The first image build is retained and is not a deployment candidate.

Live Hub values differ from the checkout in resource CPU values and other profiles. The Sensor
Data profile itself matches exactly. Fresh values and revision guards pass before deployment.
The upgrade preserves live values and changes only the Sensor Data image. Hub revision 38 uses
the existing chart version 4.4.1. The running Hub configuration loads the new image.

All 52 claim identities and specifications match. Existing user-server identities and
specifications also match. Existing user servers were not restarted. Future Sensor Data starts
use the new image.

Native acceptance uses UID 1000, disposable scratch, no persistent claim, and no Kubernetes API
token. Five startup cases pass against the published image. Original bytes, modes, and inodes
remain intact. Repeated launches preserve checkpoints without another backup. Authenticated
loopback Jupyter requests load the notebook and create and list its checkpoint. The source
notebook remains unchanged. The original Job completes and its container exits zero.

The final profile checks pass all 31 tests. The aggregate after the image-reference update
passes 4,904 main tests and 148 Dagster tests, with eight documented skips. Earlier failed
checks and the superseded image build remain in the evidence. No failed result is relabeled.

Fixture cleanup passes a server dry run and a UID-guarded foreground deletion. Native reads
confirm the original Job and Pod are absent. Private evidence is archived under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-checkpoint-access-closeout/`.

```json
{
  "image": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-sensor-jupyterhub@sha256:2a586b8368f1c561ae661ef465f0e66991676eaa0045016c507f4395fb069f12",
  "helperSHA256": "a08731a4e6b58e5d5d0a3a88291bd9a1571ec8c5f9af9e207e482e7ffd7e04cf",
  "nativeJobUID": "6ab15940-5bcd-4b01-a465-4580715b79f2",
  "nativePodUID": "d0b7570d-83ca-4103-a2c0-b56e3ab49ec7",
  "jobCompleteAt": "2026-10-10T13:39:51Z",
  "containerExitCode": 0,
  "hubRevision": 38,
  "claimCount": 52,
  "fixtureAbsent": true,
  "existingUsersNotRestarted": true,
  "finalAggregateExitCode": 0
}
```

The shared tracker changes concurrently after this slice starts. Other task deletions are
excluded from this slice and its completion claim. Their actor and intent are not established
here. The owned tracker review contains only the checkpoint marker and status. It preserves all
other baseline requirements in a virtual review copy. The actual shared tracker is not
overwritten with that copy.
