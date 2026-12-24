# Splat reviewer

The shared viewer serves the local review and the public Map page. The local viewer links these
files and loads the current local catalog. Keep local exports and diagnostic data under
`tmp/tasks/splat/`.

The viewer supplies the `three` and `three/addons/` import-map entries, an `aside`, an `#error`
node, and a scene. `attachSeedReference` also receives the trained splat. Data URLs resolve
relative to the viewer document: `camera-path.json` and the selected reference PLY files.

The camera path starts hidden. Selecting Trained splat clears its checkbox and visibility. The
checkbox can enable the path explicitly. Reference-loading failures restore the clean trained
view. The versioned module import matches the current generated HTML so cached older modules do
not retain the previous behavior.

The files in `tmp/tasks/splat/splat-review-2026-11-14/` link to this viewer. The standalone
public viewer uses its own image, Service, and `/splats` Ingress rule. It shares the Map
hostname. Build the image in Kubernetes:

```bash
IMAGE_NAME=ihv-splat-review TAG=<yyyymmdd-name> DOCKERFILE=splat/review/Dockerfile.review \
  bash k8s/images/build_support_image_in_k8s.sh
```

The builder stages the files that `splat/review/review-sources.list` names. Move the image in
`deployment.yaml` to the published digest with
`python3 -m dev.tools.image_pins update NEW --from OLD`, and then apply it. The public viewer
serves trained exports. The SfM and camera path overlays are available in the local reviewer.

Select a column heading to sort the table. Select a model to see its notes and metrics. **File
size** shows MiB and sorts by byte count. Hover over a size to see the exact count. Use
**Show** to filter published splats or experiments. The table scrolls at a fixed height. Drag
the lower right corner to resize the floater. The current tab retains sort and size. Capture
dates come from the source set. Date sorting uses the splat export time to order rows that
share a date. Set capture date sorts same-day captures by splat date and time. Store
`splatCreatedAt` as an ISO 8601 timestamp with a time zone. Historical timestamps use the
original local export times.

**Splat date** shows the export time as `HH:mm` in Pacific Time when the record has a
timestamp.

When a splat opens or the page reloads, the table scrolls to the active row and shows it even
if saved filters would hide it. Changing a filter applies that filter to the full table again.

## Publication paths

Publish an approved, verified PLY in
`IHV/SORTED/BLOCKS/<block>/<capture-date>/splat/<set>/<sha256>/splat.ply`. Add one record for
each approval to [approved_splats.json](../../ingestion/config/approved_splats.json), with the
fields of `ApprovedSplat` and the `reason` for our approval. The Dagster asset
`map_splat_04_publication` in `map_splat_workflow_job` gives each record to
`ingestion.workflows.splat_publication.publish_approved_splat`. The publisher copies the
verified export and checks an unsigned range read. A sibling `publication.json` binds its
capture, size, and SHA-256. The asset report lists a splat only after its public receipt
verifies, and it keeps the error of an approval that fails. Add the object to the public
catalog after the report lists it. The publisher copies the source and does not move or delete
it. Assets in `IHV/EXPERIMENTS/SPLATS/PUBLIC/` are PLY or SPZ files named
`<scene>-<sha256>.ply` or `<scene>-<sha256>.spz`, and they have the experiment label in the
catalog. The download link keeps the format of the served file. The current public catalog
contains the accepted P July 24 composition and its review experiments.

## Camera and panel state

The two B North 4k i360 coverage experiments include **Walking height**, **Above vines**, and
**Drone pullback** views. **Sky backdrop** is an optional, direction-aligned texture from the
same capture. It loads on demand. The neutral backdrop remains available so that the reviewer
can inspect coverage gaps.

`review-controls.js` keeps camera position, orbit target, up direction, zoom and field of view
when following model links or reloading. The viewer shares camera positions among models in the
same coordinate frame. An independent experiment can declare a camera frame in the catalog and
retain its own position. Panel size and collapse remain shared in the browser tab. Invalid
saved views are ignored. Controls remain usable when browser storage is unavailable.

Left-drag or drag with one finger to look around from the current camera position. Scroll over
the scene to move forward or backward along the new viewing direction. Slow scrolls make small
moves, and fast scrolls travel farther. Right-drag uses the overview scale for lateral pan at
any distance from the look target. Middle-drag and pinch also move the camera and look target
together.

The floater includes **reset pos.**, which returns to the selected model's overview. Its
collapse button hides all floater content, including controls added by the overlay modules.
Only a **>** button remains. The panel state also survives navigation and reload.

Link this module into the generated viewer directory with the other maintained modules. Call it
after selecting the initial overview and before waiting for the model to load:

```js
import { attachReviewControls } from "./review-controls.js?v=20261118-controls-v1";

selectView("overview");
attachReviewControls({ camera, controls, selectView });
```

## Filters, generation details, and comments

Use **Block** and **Source** together with **Show** to narrow the catalog. A joint capture
appears under both source filters. **Visibility** hides or restores a row in the current
browser. **Show hidden** lets the reviewer restore hidden rows. Direct model links still load.

**Generation details** shows the available capture and training settings. Add a `generation`
object to a catalog row for verified run parameters. Add `source: "drone"`, `source: "i360"`,
or both values as an array. Older rows retain their existing parameter descriptions.

The viewer loads the SPZ of a row and shows **Full PLY** to load the PLY of the same model.
Each splat has two links: `?model=KEY&format=spz` and `?model=KEY&format=ply`. The `file` of a
row does not change. The map frontend reads the published PLY path from it. A PLY row names its
SPZ in `spz: { file, bytes }`, and an SPZ row names its PLY in `ply: { file, bytes }`. Every
SPZ comes from a PLY. Thus a row with an SPZ also lists its PLY.
`splat/review/review-catalog.test.mjs` requires both formats for every row.

Some SPZ rows came before this rule, and their PLY rows now serve the same two files. Each of
them names its PLY row in `duplicateOf`. The table hides such a row for every reader, and
**Show hidden** shows it with a disabled **Duplicate** button. Its `?model=` link and its
comments stay. A test requires the named row to serve files with the same SHA-256. A published
PLY has another path than its experiment copy.

The **Splat parameters** column shows the `name` of the row. A row without a `name` shows its
`parameters` text. Give a row a `name` when its parameters run past 40 characters. Leave out
the block, dates, and source, because other columns show them. The full `parameters` text shows
on hover and in the **Generation details** panel. A test in
`splat/review/review-catalog.test.mjs` requires each shown name to be unique and at most 40
characters.

**Comments** are shared and public on the standalone viewer. They are stored by stable catalog
model key in the comments service's persistent volume. Build `Dockerfile.comments` in
Kubernetes and apply `comments-deployment.yaml` with the published digest before deploying the
viewer proxy. A local static preview needs that backend to post comments. Catalog filters and
visibility work without the backend.
