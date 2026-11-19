# Splat reviewer

The shared viewer serves the local review and the public Map page. The local viewer links
these files and loads the current local catalog. Keep local exports and diagnostic data under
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
hostname. Build the image in Kubernetes with `k8s/images/build_support_image_in_k8s.sh` and a
source archive that contains the viewer files and `splat/review/public/direction-trials.js`.
Apply `deployment.yaml` with the image digest. The public viewer serves trained exports.
The SfM and camera path overlays are available in the local reviewer.

Select a column heading to sort the table. Select a model to see its notes and metrics.
**PLY size** shows MiB and sorts by byte count. Hover over a size to see the exact count.
Use **Show** to filter published splats or experiments. The table scrolls at a fixed height.
Drag the lower right corner to resize the floater. The current tab retains sort and size.
Historical splat dates use the local export file dates. Capture dates come from the source set.

## Publication paths

Publish an approved, verified PLY in
`IHV/SORTED/BLOCKS/<block>/<capture-date>/splat/<set>/<sha256>/splat.ply`. Use
`ingestion.workflows.splat_publication.publish_approved_splat` to copy a verified export and
check an unsigned range read. A sibling `publication.json` binds its capture, size, and SHA-256.
Add the object to the public catalog after the publisher returns that receipt. Assets in
`IHV/EXPERIMENTS/SPLATS/PUBLIC/` have the experiment label in the catalog. The current public
catalog contains the accepted P July 24 composition and its review experiments.

## Camera and panel state

`review-controls.js` keeps camera position, orbit target, up direction, zoom and field of view
when following model links or reloading. State stays in this browser tab's session storage,
scoped to the viewer document path. The models must use the same display coordinate frame.
Invalid saved views are ignored. Controls remain usable when browser storage is unavailable.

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
