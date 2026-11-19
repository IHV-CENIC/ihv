# Diagnostic reviewer controls

These browser modules own camera, panel, camera-path and SfM reference controls for the local
Splat reviewer. Link them into the generated viewer directory instead of making independent
copies. Keep capture data and generated HTML under `tmp/tasks/splat/`.

The viewer supplies the `three` and `three/addons/` import-map entries, an `aside`, an `#error`
node, and a scene. `attachSeedReference` also receives the trained splat. Data URLs resolve
relative to the viewer document: `camera-path.json` and the selected reference PLY files.

The camera path starts hidden. Selecting Trained splat clears its checkbox and visibility. The
checkbox can enable the path explicitly. Reference-loading failures restore the clean trained
view. The versioned module import matches the current generated HTML so cached older modules do
not retain the previous behavior.

For the active viewer, the module paths in `tmp/tasks/splat/splat-review-2026-11-14/` link to
these maintained files. This does not create another browser instance or modify any PLY. Keep
production viewer and ingestion adoption as separate qualification tasks.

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
