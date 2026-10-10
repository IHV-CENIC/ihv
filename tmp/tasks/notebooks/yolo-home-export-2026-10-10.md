# YOLO notebook home-export publication

The notebook's dataset instructions incorrectly direct personal exports into the read-only CVAT
mount. Only the **Locate a YOLO Dataset** Markdown cell changes. The procedure matches the
Notebook guide. Personal ZIP exports unpack into the writable home. The procedure sets absolute
dataset and image-list paths and selects `DATASET_YAML` in the current kernel. Prepared shared
exports remain valid read-only inputs. Executable notebook cells are unchanged.

All 22 profile tests pass. The new behavior test executes the procedure after configuration and
before dataset selection. It checks kernel selection, absolute train and validation paths, and
unchanged shared bytes. The notebook prose scores 0.63. The aggregate passes 4,905 main tests
and 148 Dagster tests, with eight documented skips. The final image-reference profile checks
pass all 22 tests. Native publication, fresh payload acceptance, guarded deployment, and
fixture cleanup pass.

The live notebook ConfigMap differs from the maintained source in two notebook keys. The
training notebook receives this repair. The semantic notebook has five pre-existing Markdown
punctuation changes. Its executable cells and all other payloads are unchanged. The guarded
sync includes those maintained punctuation changes. An immutable five-file payload snapshot
feeds the native build.

The one-off Kaniko build adds the payload to the current immutable YOLO image. It preserves
installed packages, environment, and startup command. It uses the maintained build stages,
registry Secret references, resource bounds, and build-node exclusions. A distinct Job and tag
preserve earlier builds. The Job has zero retries and a 45-minute deadline. No local container
engine is used.

Fresh native acceptance verifies all five packaged hashes against maintained source. It runs
the published instructions as UID 1000 in disposable scratch. Prepared read-only input,
current-kernel home selection, and absolute train/validation/test paths pass through the pinned
Ultralytics reader from another working directory. Shared bytes remain unchanged. The original
fixture Job completes and its container exits zero. No production CVAT claim or model training
is used. Full authenticated profile acceptance remains open.

Hub revision 39 is deployed. Fresh value and revision guards precede the upgrade. Only the YOLO
image changes in current live values. The running Hub loader confirms the pinned image. All 52
claim identities and specifications remain intact. There are no existing user servers in the
preserved baseline. The Hub deployment identity remains intact and its rollout is available.

The first runtime-loader command lacks the mounted configuration directory on its import path.
Adding that documented directory fixes the command. The failed receipt is retained. Full
authenticated startup and restart acceptance remain open behind CVAT backend recovery.

UID-guarded foreground cleanup removes only the original completed native fixture Job and Pod.
Fresh reads verify both are absent. The immutable build Job and payload snapshot remain
retained. Both Standards and Intent reviews clear the owned slice and the documentation
correction.

Private evidence is published under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-yolo-home-export-publication/`.
Its inventory records each file's byte length and SHA-256. Every file is verified after
publication.

Owned files include the training notebook, profile regression tests, and Notebook guide. They
also include the YOLO image references in Hub configuration and the environment-check Pod. The
tracker, changelog, and this dated record complete the owned slice. Other dirty work and
working-on markers remain outside this slice. Immutable baselines and private receipts are
under `/tmp/ihv-yolo-export-closeout-20261010/`.

The aggregate completes before the three image-reference substitutions. The final focused
profile tests then check the published digest in Hub configuration, the environment-check Pod,
and the profile-image contract. Each substitution is the same YOLO digest. No executable code
changes after the aggregate. Final lint covers the completed owned source.

```json
{
  "buildJob": "build-yolo-export-20261010",
  "buildJobUID": "bcb812c2-1af8-4010-9a22-b4c0e6327536",
  "buildPodUID": "a1ca08ba-76d7-4b6a-9388-00d0e1926be5",
  "publishedImage": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/yolo-jupyterhub@sha256:1aa168efa41b8eb8ab268c453ed90fe3652c59df32babfb4ab30f8e449f93ea0",
  "nativeFixtureJob": "yolo-home-export-native-20261010",
  "nativeFixtureJobUID": "ef28758e-f6f0-4dd6-a95e-2d8ca9daa05b",
  "freshPayloadAcceptance": "passed",
  "hubImageDeployment": "passed",
  "helmRevision": 39,
  "fixtureCleanup": "verified absent",
  "fullAuthenticatedStartupAcceptance": "open behind CVAT backend recovery"
}
```
