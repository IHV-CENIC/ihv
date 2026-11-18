# Diagnostic review overlays

These browser modules own the camera-path and SfM reference controls for the local Splat
reviewer. Link them into the generated viewer directory instead of making independent copies.
Keep capture data and generated HTML under `tmp/tasks/splat/`.

The viewer supplies the `three` and `three/addons/` import-map entries, an `aside`, an `#error`
node, and a scene. `attachSeedReference` also receives the trained splat. Data URLs resolve
relative to the viewer document: `camera-path.json` and the selected reference PLY files.

The camera path starts hidden. Selecting Trained splat clears its checkbox and visibility. The
checkbox can enable the path explicitly. Reference-loading failures restore the clean trained
view. The versioned module import matches the current generated HTML so cached older modules do
not retain the previous behavior.

For the active viewer, the two module paths in `tmp/tasks/splat/splat-review-2026-11-14/` link
to these maintained files. This does not create another browser instance or modify any PLY.
Keep production viewer and ingestion adoption as separate qualification tasks.
