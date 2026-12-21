# Images with the overlay receipt module, December 21

On December 21 we built the splat-trainer runtime and the COLMAP runner image that carry
`ingestion/workflows/splat_training_overlay.py` (commit `cb684e4d1`). A pin also ships every
other change since the pinned build. We decided the same day to ship both pins.

## Builds

| Image                  | Source      | Digest                                                                    | Path                                                      |
| ---------------------- | ----------- | ------------------------------------------------------------------------- | --------------------------------------------------------- |
| splat-trainer runtime  | `42abd38c8` | `sha256:bcff448cb15f13f39bd453cda2cee3c7db5952b38976304d8992caff9968402b` | `build_images_in_k8s.sh`, crane append on base `103d0e97` |
| `colmap-runner-caspar` | `20e5e9483` | `sha256:392a4c030fbc418bbc3c849c3d19db751b2e1bad82f31fb56d2c372ab8f075d9` | CI pipeline 99248, `REVIEW_IMAGE_FILTER`                  |

- The trainer build used the settings of the December 20 build, with
  `GIT_CLONE_REF=42abd38c8700f4b1ad5048a33cb3a8908c02c2e7` and tag `runtime-42abd38c8700`. Its
  layer holds `opt/splat/runtime/ingestion/workflows/splat_training_overlay.py`
  ([log](runtime-build.log)).
- The scene configs run `colmap-runner-caspar`, the COLMAP Dockerfile on the pinned Caspar
  solver base. No file pins plain `colmap-runner`, so we did not build it.
- CI pipeline 99246 was canceled before its publish job started, because a push to main made it
  redundant. Pipeline 99248 published the image in 461 s ([log](caspar-publish.log),
  [create](caspar-pipeline-create.log)). Its build step ran `splat_ground_admission --help` and
  the other import checks of the image.
- `42abd38c8` and `20e5e9483` change no file of either image after `cb684e4d1`. They change a
  Job manifest and the analysis tools.

## Smoke check of the trainer runtime

[make_smoke_job.py](make_smoke_job.py) writes a CPU Job that imports the runtime modules from
`/opt/splat/runtime`, as the trainer does. Job `splat-overlay-smoke-bcff448c` (UID
`ed65fed2-9c7b-4fda-ac16-ae77d9557471`) on `pas.lasv.net.internet2.edu` passed in 20 s
([log](smoke.log)):

- The module loaded from `/opt/splat/runtime/ingestion/workflows/splat_training_overlay.py`.
- `depth_prior_prepare.prepare` wrote a depth receipt with a stand-in predictor, and
  `read_overlay` returned both training views.
- A sky receipt from `write_receipt` read back, and `sky_losses.sky_row_masks` built the masks
  of one view.
- The sky receipt failed as a depth receipt: "the depth prior overlay is not prepared".

## What a pin would ship

| Pin                                         | Now                                               | Changes since the pinned build                        |
| ------------------------------------------- | ------------------------------------------------- | ----------------------------------------------------- |
| `TRAIN_IMAGE` in `scene.yaml` and 3 scenes  | `fa7c0c8a…`, from `96fb50f7`                      | 5 runtime commits                                     |
| `COLMAP_IMAGE` in `scene.yaml` and 3 scenes | `colmap-runner-caspar@d50f357b…`, from `b4410c12` | 29 commits of the COLMAP context, from December 13 on |

The 5 runtime commits and their evidence:

| Commit      | Change for training                           | Evidence                                                           |
| ----------- | --------------------------------------------- | ------------------------------------------------------------------ |
| `b5e7fb514` | The cache hash uses `sha256_file`             | The digests equal `hashlib`                                        |
| `a36a11c63` | The DA3 loader module                         | Only the prepare scripts load it                                   |
| `cb684e4d1` | The overlay receipt module                    | The smoke Job above                                                |
| `d3f8f4ae9` | The cache binding moves into `prepared_cache` | A CPU run on December 21 gave the binding of the December 17 cache |
| `00f9d12c1` | New COLMAP budget functions                   | The functions that the trainer imports did not change              |

No GPU training run used `bcff448c` yet. The 29 COLMAP commits include the ground admission
chain, the seed fill, the sky binding, the phase runner, and the mapper snapshot handoff.

## Pins of December 21

We chose to ship both pins before a qualification run. `python3 -m dev.tools.image_pins update`
moved 4 references of each image, in `splat/configs/scene.yaml`,
`scenes/h4-20260107-multisource.yaml`, `scenes/h4-20260107.yaml`, and
`scenes/p-2025-10-02-m3m-dji-202510021649-002.yaml`.

| Pin            | Old         | New         |
| -------------- | ----------- | ----------- |
| `TRAIN_IMAGE`  | `fa7c0c8a…` | `bcff448c…` |
| `COLMAP_IMAGE` | `d50f357b…` | `392a4c03…` |

- No image copies these scene configs. `scene_env.sh` reads them from the checkout, so the next
  scene run uses the new images.
- `image_pins report` shows one digest in use for each image. `test_scene_colmap_image.py`
  checks the Caspar name, not the digest, and its note about run v7 on `d50f357b…` stays true.
- `tests/splat` and `tests/dev` passed: 992 tests.
- The next scene run is the first GPU training on `bcff448c` and the first COLMAP run on
  `392a4c03`. TODO.md asks us to compare it with run v7 of December 13.
