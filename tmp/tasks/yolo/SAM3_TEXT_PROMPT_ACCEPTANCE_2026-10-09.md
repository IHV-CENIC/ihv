# SAM3 label text prompts: October 9 deployment

The SAM3 interactor can use the selected CVAT label as a text prompt. A positive click first
segments an example object. The adapter combines the example's bounding box with the label. It
finds separate matching instances. A box can supply the example directly. The API also accepts
text alone. The native UI starts from a click or box.

Text prompting defaults to off. Existing click-only segmentation remains available. The change
uses CVAT's existing confidence, mask, polygon, and region-of-interest contracts. Negative
clicks refine the example. They do not directly exclude other instances.

## Runtime and images

This feature retains CVAT `2.73.0`, Transformers `5.15.0`, PyTorch `2.13.0+cu130`, and the
mirrored `facebook/sam3` checkpoint. The live server reports CVAT `2.73.0`. The GPU canary
reports the stated PyTorch and Transformers versions. YOLO images and checkpoints are
unchanged.

| Component | Published image digest                                                    | Build Job                                                   |
| --------- | ------------------------------------------------------------------------- | ----------------------------------------------------------- |
| SAM3      | `sha256:a0fcd9a99b94ae9c82c29a7264960096b8f8adf7ad4e4c9cf647ee9cf8341d9c` | `build-cvat-sam3-shim-20261009-text-prompts-v2-130035`      |
| Frontend  | `sha256:19e12941cbc6bc555dec205bd44f1db83e49017eb2e55fe665a9bd7f09f42dff` | `build-cvat-semantic-frontend-20261009-text-prompts-125641` |

Both images use the `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/` repository. Before
changing an image, the patches test the current UID, resource version, and replica count. SAM3
was parked at zero before the production check. The check started it temporarily, then restored
zero. The frontend keeps one replica. This change does not run a full Helm deployment.

The frontend build checks the CVAT source archive SHA-256 before extraction. It applies the
patch with zero fuzz. The upstream TypeScript check and production compile pass. The deployed
asset `cvat-ui.13335340ea7ce3f12be9.min.js` contains the new label-prompt control. The build
also reports existing dependency, optional canvas, Browserslist, and webpack warnings.

## Checks

The final focused HTTP, SAM3, and deployment checks pass: 38 tests. Ruff, scoped mypy,
ShellCheck, Hadolint, and whitespace checks pass. The earlier repository `make build test`
passes with 4,714 tests and 38 skips. The 148 Dagster tests also pass. The aggregate lint run
stops at an unrelated prose error in
[CROPMIND_MEETING_2026-10-09.md](CROPMIND_MEETING_2026-10-09.md). This work does not change
that file.

The isolated GPU canary uses task 13, frame 0. This vineyard image has 1,536 by 1,536 pixels.
Its masks have full image bounds and valid run-length encoding. Distinct predictions remain
separate masks.

| Prompt                                | Nonempty masks | Empty mask sentinels |          Time |
| ------------------------------------- | -------------: | -------------------: | ------------: |
| `leaf` text                           |            114 |                    0 | 27.85 seconds |
| `leaf` text and click at `(270, 704)` |            121 |                    2 | 32.96 seconds |
| Click at `(270, 704)`, text off       |              1 |                    0 |  2.87 seconds |

The empty sentinels use CVAT's existing empty-mask encoding. These checks prove inference and
response compatibility. They do not establish the quality of every leaf boundary.

The final image passes through CVAT's production interactor API on task 13, job 7, frame 0. All
three calls return HTTP 200, distinct masks, valid run-length encoding, and confidence scores.
The full-frame masks span `(0, 0)` to `(1535, 1535)`. The cropped masks span `(200, 600)` to
`(599, 899)`. These bounds match the selected region of interest.

| Prompt                                         | Nonempty masks | Empty masks |          Time |
| ---------------------------------------------- | -------------: | ----------: | ------------: |
| `leaf` text and click                          |            121 |           2 | 37.69 seconds |
| `leaf` text and box within the selected region |            200 |           0 |  6.85 seconds |
| Click, text off                                |              1 |           0 |  6.67 seconds |

The annotation JSON is identical before and after these calls. Its SHA-256 is
`9e3570ea4fd86a75e07cfee61b5e9e288450f4a7417c79be1f0822fc3d3895a6`. The test removed the
temporary canary Deployment and ConfigMap. It restored SAM3 to zero replicas and kept the
frontend at one replica. The parked health check passes. See the
[API results](../../../yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.json).

## Native browser check

The authenticated Chrome session passed the label switch, request, mask preview, and confidence
filter checks on October 9. Task 13, job 7, frame 0 used the existing `canopy` label. The
native UI sent `text_prompts: ["canopy"]` with a positive click at
`(258.306640625, 687.279296875)`. CVAT's interactor endpoint returned HTTP 200 with 78 separate
masks. Their confidence scores range from 0.050515 to 0.956598.

The preview displayed two masks at confidence 0.5, thirteen at 0.2, and one at 0.9. These
counts match the returned scores. The sidebar retained its four existing frame objects. The
test did not select Done or Save. The saved annotation JSON remains identical to the checksum
above, with 373 shapes. The test restored SAM3 to zero replicas. The frontend retains one ready
replica.

Chrome input and observation commands then timed out. The remaining native checks are polygon
conversion and click-only mode. The test could not confirm preview cancellation or restoration
of the local tool settings. The last observed preview had text prompting enabled, box mode
disabled, and polygon conversion disabled. Its confidence threshold was 0.89. Press Escape in
CVAT to cancel the preview before further annotation work.

Earlier browser attempts could not verify the admin-enforced access policy during temporary API
authentication. This attempt used the user's existing login and passed that access check. The
later timeouts occurred in browser control after successful inference.
