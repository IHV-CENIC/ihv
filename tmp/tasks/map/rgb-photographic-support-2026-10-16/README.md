# RGB photographic support follow-up

Date: 2026-10-16 PDT. The RGB repair and release holds remain open.

The retained eleven-view heightfield has 152,629 pixels without admitted sources. Native
comparisons now assign each missing pixel to geometric rejection. Image masks and color
filtering do not explain this missing area. Sparse photographic tracks do not yet establish
support at these locations. No repair candidate is accepted.

This follows the [original isolation record](../rgb-texture-isolation-2026-10-15/README.md).
The active task remains “Resolve July 3 B-North RGB northeast texture stretching before visual
release,” under “Map Application TODO → Priority Tasks.”

## Fixed inputs and scope

The slice starts from commit `ac2207931089f93fccd49c2362f85b39e18af8be` with a clean index. The
[workspace baseline](evidence/workspace-before.json) records the initial state. Owned changes
are this record, its evidence, `map/TODO.md`, and the October 16 changelog entry. Executable
incident tools remain outside the repository, at `/tmp/ihv-rgb-photographic-support-20261016/`.

Twelve exact source reads total 527,020,337 bytes: the original mesh and eleven undistorted
images. Each read checks its ETag, length, full SHA-256, and post-read identity. All twelve
proofs match the prior native trial exactly. The complete geometry proof also matches. This
includes the four-centimetre grid, float32 coordinates, DSM, camera definitions, and mesh
hashes. See the [input proof](evidence/input-proof.json) and
[native comparison proof](evidence/native-admission-proof.json).

These experiments measure admission on the fixed window. They do not qualify a new surface,
source position, full scene, or publication. The original native smear still fails all three
fixed regions. Nearby detail controls remain clear.

## Native rejection comparison

The new Job uses the same pinned native image and settings as the prior eleven-view trial. Its
first case changes only color outlier removal, from `gauss_clamping` to `none`. Its second case
changes only geometric visibility relative to that first case.

| Case                                   | Original missing pixels admitted | Original missing pixels still rejected |
| -------------------------------------- | -------------------------------: | -------------------------------------: |
| Retained strict baseline               |                                0 |                                152,629 |
| Strict, color filtering disabled       |                                0 |                                152,629 |
| Occlusion and color filtering disabled |                          118,395 |                                 34,234 |

The first case reproduces the complete native cost table and label vector byte for byte. Color
filtering therefore does not cause the missing mask on these inputs. Disabling occlusion admits
118,395 original missing pixels. All 34,234 remaining pixels match the independent angle and
frustum rejection mask exactly. These comparisons use exact pixel membership, not equal totals
alone. See the [native proof](evidence/native-admission-proof.json).

This is a diagnostic result. Disabling visibility admits blocked source views and cannot
qualify repair. Neither native probe receives a repair verdict. No production texturing setting
changes.

The native build recipe pins `mvs-texturing` commit `c5a4d0c9a434553533c6e39d426e349fcfa5f48d`.
The retained recipe and upstream source describe a 75-degree angle limit, valid projected
vertices, and three vertex visibility rays. The actual native ablation results establish the
rejection split. The independent numerical probes do not replace the native BVH. See the
[build identity](evidence/native/outputs/native-source-identity.json) and the
[pinned upstream implementation](https://github.com/OpenDroneMap/mvs-texturing/blob/c5a4d0c9a434553533c6e39d426e349fcfa5f48d/libs/tex/calculate_data_costs.cpp).

## Image content and visibility probes

The independent image check follows the corner-connected black-pixel mask and four-neighbor
interpolation rules. Every missing location projects into valid image content in at least one
view when the angle gate is omitted. Image validity rejects no additional pixels among the
118,395 locations with a possible angle and frustum candidate.

Twelve fixed samples represent the largest missing components. Their 43 angle-eligible camera
probes each have at least one blocked vertex ray against the unchanged heightfield. Nearest
hits range from 0.074 to 8.947 metres from the sampled vertex. These are numerical probes with
the native relative near tolerance. They are not native BVH replay or photographic
correspondence. See the [image and ray probes](evidence/image-support.json).

The [source patches](evidence/source-patch-montage.png) show actual projected image content.
Their red markers indicate proposed surface projections. Valid image content does not prove
that a marker depicts the proposed surface point. See the
[sample locations](evidence/unsupported-location-overlay.png).

## Photographic feature tracks

A first three-camera check produces 45 accepted tracks inside the window. None lands at an
original unsupported pixel. The expanded check uses all eleven source images, with up to 16,000
SIFT features per crop. Descriptor ties can slightly exceed this requested cap. Crop bounds
come from the fixed surface projection, with a 160-pixel margin.

The expanded check matches every camera pair. It keeps mutual descriptor matches with a Lowe
ratio below 0.65. A track needs at least three distinct cameras, positive depth, and at least a
five-degree ray angle. Its maximum reprojection error must stay within 1.5 pixels. Components
with repeated camera observations are rejected.

This check accepts 80 tracks inside the fixed window. Their median absolute height difference
from the candidate is 0.009 metres. The 95th percentile is 0.031 metres, and three tracks
differ by more than 0.10 metres. These values describe agreement under the retained
calibration. They are not surveyed accuracy or a guarantee of correct static correspondence.

None of the 80 tracks falls at an original unsupported pixel. Thus this bounded check supplies
nearby photographic controls but no accepted support for the missing pixels. The feature cap,
matching gates, and foliage can limit this sparse check. Zero accepted tracks does not prove
that existing photographs lack usable support or that new captures are necessary. See the
[full feature receipt](evidence/all-view-feature-support.json),
[track overlay](evidence/photographic-track-overlay.png), and
[photographic controls](evidence/photographic-feature-controls.png).

## Native execution and preservation

The isolated Job is `odm-rgb-photo-admission-20261016t1435`, UID
`bd957c63-09ac-4684-b2fb-9235cf64d51d`. It completes at 07:34:50 PDT on October 16. Both fetch
and native containers exit zero. The pinned native digest is
`sha256:a96f56dbc4f775e352fb2b3acc472bb59f456c0948a699eb1c433659dccfbdf7`.

The Job has a 1,800-second deadline, no retry, and private four-GiB temporary storage. Native
requests equal limits at one CPU and eight GiB. Native processing receives no AWS credentials
or service account token. The fetch uses existing Secret references for GET and HEAD only. No
PVC mount, source write, catalog write, image build, deployment, or publication occurs.

The collector retains nine artifacts with exact chunk lengths and complete file hashes. It
releases its bounded evidence wait only after all local hashes pass. The first post-log
snapshot precedes the Pod's terminal state. A separate terminal read confirms completion and
preserves both snapshots. The external runner now waits for the Job completion condition before
its final state read. This observer race does not change native processing or results.

Fresh checks preserve all 1,774 original source entries and the catalog, asset, and product
records. The scratch claim, original RGB processor, and shared daemon preserve their UIDs and
complete specifications. See the
[preservation proof](evidence/source-catalog-preservation.json).

## Validation and reviews

The original mapping command still returns the expected exit one with
`FAIL_NATIVE_MAPPING_STRETCH`. All three smear regions fail the unchanged threshold. Six
independent mask, projection, and ray controls pass. Four controls exercise the actual feature
triangulation and rejection expressions. Four controls exercise the actual chunked collector,
including truncation and same-length corruption. Numerical controls test mechanics only.

Native Bash syntax, ShellCheck, and both API-server dry-runs pass without warnings. Independent
Standards and Intent reviews find no current blocker in the admitted packet. Final repository,
record, and preservation checks appear in the [validation record](evidence/validation.json).
The [source audit](evidence/source-audit.json) retains exact scripts, frozen payloads, and
reviews. No maintained runtime module changes, so this slice does not rerun runtime unit tests.

## Remaining repair

The missing mask reflects the current surface and geometric admission rules. Removing folds
alone did not repair the surface or provide usable source support. A later candidate must
recover photographic support for the occluded and angle-rejected areas. It must check its
surface against withheld photographic tracks before a full-scene trial. Sparse nearby agreement
cannot qualify those missing areas.

Keep the original failure, source-position hold, and publication hold. Missing or untextured
areas cannot pass visual repair. These results establish neither a need for new captures nor
complete support from the existing captures.
