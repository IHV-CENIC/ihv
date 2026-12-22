# Unit tests for the map frontend

December 21, 2026. We chose Vitest for the map frontend, and a first slice of three parts.

## Starting point

`tests/map/frontend` holds 13 Python test files. 12 of them start Node 17 times, and each run
imports real TypeScript modules from a JavaScript string. Node loads a module only when its
relative imports end in `.ts`. In `map/frontend/src`, 206 of 217 relative imports have no
extension, and 50 imports use the `@/` alias. Some tests rewrite imports and load the module
from a `data:` URL. The other modules, including `mapCatalogRecords.ts`, the UI state modules,
and every React component, have only checks that read the source text.

Four rolldown scripts in `dev/regressions/frontend` compare a module with a baseline commit.
They check a refactor once, and no gate runs them.

## Choice

Vitest reads `vite.config.ts`, so extensionless and `@/` imports resolve as in the build. Tests
are typed `*.test.ts` files. A pytest wrapper runs `npm test`, as
`tests/map/better_auth/test_node_suite.py` does, so `make test` and the CI `test` job run it
with no new job.

## Part 1: the runner, the gate, and two modules

We added `vitest@^5.1.2` with npm 12.0.2, the version that `dev/install/install_npm.sh` pins.
Our Mac had npm 11.21.3, so we ran `npx -y npm@12.0.2`. The lockfile gained 18 packages, and
`@jridgewell/sourcemap-codec` moved from 1.5.5 to 1.6.0. Other entries changed only their `dev`
and `devOptional` flags. `better-auth` names `vitest` as an optional peer, so Vite and rolldown
are no longer dev-only. CI and the frontend image run a plain `npm ci`, so they install the
same packages. npm 12 holds back the install script of `fsevents`, as it did before.

`vite.config.ts` gained a `test` block that reads `test/**/*.test.{ts,tsx}`. `tsconfig.json`
includes `test`, so `tsc` checks the tests too. `npm test` runs `vitest run`, and the root
`map:test` script and `make map-test` run it from the root.

`tests/map/frontend/test_vitest_suite.py` runs `npm test` with the JSON reporter. The gate
fails when the command fails or when a test has a status other than `passed`. It also fails
when no test runs, or when a test file under `map/frontend/test` does not run. We checked each
case:

| Case                                              | Gate |
| ------------------------------------------------- | ---- |
| The two test files                                | Pass |
| A file with one skipped test                      | Fail |
| A file with one failed test                       | Fail |
| `include` that leaves out `uiStateSchema.test.ts` | Fail |

`test/catalog/mapCatalogRecords.test.ts` has 17 tests of `buildMapDatasets`, and
`test/uiStateSchema.test.ts` has 28 tests of `decodeUiState`. The expected values come from the
contracts of the two modules, not from their output. The catalog tests cover the saved
vegetation index, RGB rendering, clip view, order, and selection. They also cover numeric IDs,
saved values that are not records, and the IDs `constructor` and `toString`. These IDs name
`Object` prototype members that a plain record lookup reaches. We ran mutations of both
modules:

| Module                 | Caught                                                                                                                    | Equivalent                                     | Not pinned                      |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- | ------------------------------- |
| `mapCatalogRecords.ts` | 9: eligibility checks, type guards against prototype members, view match, clip asset, order, selection overlap, selection | 2: `.map` spread, `== null` for a record check | 1: the `""` key                 |
| `uiStateSchema.ts`     | 4: `some` for `every`, copy of a record, zoom check, version check                                                        | 1: `typeof` before `Number.isFinite`           | 2: custom prototypes, key order |

The first run missed the version check, because the test gave an old version with no fields. A
test with valid fields under versions 1 and `"2"` now catches it. Our review then found that
the first tests left out prototype members, the vegetation index kind, order, and selection.
The comparison script had covered them, so we added them.

We do not pin three details. `uiStateSnapshot.ts` saves no value for a dataset without an ID,
so the `""` key never holds a saved value. `decodeUiState` reads only own values, and
`JSON.parse` never gives an object a custom prototype. Code that reads the decoded state does
not depend on the order of its keys.

The unit tests replace `dev/regressions/frontend/verify_catalog_restore.cjs` and
`verify_ui_records.cjs`, and we removed both. Part 3 replaced the other two.

`dev/analysis/analysis.toml` marks `*.test.ts` and `*.test.tsx` files as test entry points.
Before that change, the index read the two test modules as production code, and the orphan
report listed both as unreachable. After it, the orphans stay at 37.

Vitest 5 writes the JSON reporter output to `map/frontend/.vitest/json/output.json` when no
`--outputFile` is given. `.gitignore` and the frontend image's `.dockerignore` leave that
folder out, and `dev/tools/lint_scope.py write` copied the rule to `.prettierignore` and the
markdownlint settings.

## Part 2: the Node runs

Three agents moved the Node runs in parallel, each on its own files. We then checked each file
against the old one: the case names, the number of assertions, and one mutation of each module.

| Old Python file                      | Node cases | Vitest file                                                                                      | Assertions, old and new | Python file now                                       |
| ------------------------------------ | ---------- | ------------------------------------------------------------------------------------------------ | ----------------------- | ----------------------------------------------------- |
| `test_sensor_history.py`             | 18         | `sensorHistory.test.ts`                                                                          | 54, 54                  | removed                                               |
| `test_sensor_history_aggregation.py` | 13         | `sensorHistoryAggregation.test.ts`                                                               | 41, 41                  | removed                                               |
| `test_sensor_charts.py`              | 12         | `sensorChart.test.ts`                                                                            | 73, 73                  | CSP source check                                      |
| `test_sensor_overlay.py`             | 14         | `sensorOverlay.test.ts`                                                                          | 66, 66                  | removed                                               |
| `test_sensor_view.py`                | 1          | `sensorView.test.ts`                                                                             | 28, 28                  | removed                                               |
| `test_catalog.py`                    | 5          | `mapUgcsLabels`, `catalog/mapCatalogRequests`, `mapDatasetMetadata` (2), `mapSensorPresentation` | 26, 31                  | 4 source checks                                       |
| `test_catalog_raster_state.py`       | 1          | `mapCatalogRaster.test.ts`                                                                       | 3, 3                    | removed                                               |
| `test_initial_boundary_fit.py`       | 2          | `mapBoundaryGeometry.test.ts`                                                                    | 3, 3                    | removed                                               |
| `test_splat_catalog.py`              | 1          | `mapSplatCatalog.test.ts`                                                                        | 13, 13                  | panel source check                                    |
| `test_field_capture.py`              | 1          | `fieldCaptureCaptureApi.test.ts`                                                                 | 6, 6                    | source checks, and the `index.html` upload host check |
| `test_deployment.py`                 | 1          | `vite.config.test.ts`                                                                            | 10, 10                  | deployment checks                                     |
| `test_capture_gallery_filters.py`    | 1          | `public/sources/gallery.test.ts`                                                                 | 6, 6                    | removed                                               |

The 70 cases became 70 Vitest tests. All mutations failed at least one new test: the cache
order in `sensorHistory.ts`, the bucket mean in `sensorHistoryAggregation.ts`, `connectNulls`
in `sensorChart.ts`, the faded opacity in `sensorOverlay.ts`, the window check in
`sensorView.ts`, the request credentials in `mapCatalogRequests.ts`, the bounds in
`mapBoundaryGeometry.ts`, the missing-layer skip in `mapCatalogRaster.ts`, the block split in
`gallery.js`, the date order in `mapSplatCatalog.ts`, the upload headers in
`fieldCaptureCaptureApi.ts`, the coverage rounding in `mapDatasetMetadata.ts`, and a fixed
style nonce in `vite.config.ts`.

Some assertions changed form:

- `assert.ok(x > y)` became `toBeGreaterThan`, which also requires a number.
- Label sets compare as objects with `toStrictEqual`, not as JSON text.
- A check that only read `ok` from standard output is gone, because a Vitest pass shows the
  same.
- In style-spec 26.2.1, the second argument of `createExpression` is `rootKey: string`. The old
  overlay test passed `{type: 'color'}` there, so no property spec applied. The new test passes
  the property name and keeps that behavior.
- `fieldCaptureCaptureApi.test.ts` replaces the transport module with `vi.mock`, because the
  real one loads the auth client, which needs `window`.
- `vite.config.test.ts` starts Vite in middleware mode, so it opens no port, and it closes the
  server when it ends.

The analysis listed `Element.replaceChildren` of the fake DOM in `gallery.test.ts` as
unreachable. `gallery.js` calls it inside `node:vm`, and the index does not read that plain
JavaScript, so we recorded `keep`. `map/README.md` now runs the sensor tests with
`npm --prefix map/frontend test`.

## Part 3: component tests

We added `jsdom@^31.3.0`, `@testing-library/react@^16.3.3`, `@testing-library/dom@^10.4.2`, and
`@testing-library/user-event@^14.6.15` with npm 12.0.2. The lockfile gained 45 packages, and no
other version changed. A component test names `@vitest-environment jsdom` in its first comment,
so the other tests keep the faster Node environment.

`test/components/DatasetSelectionList.test.tsx` renders the real component with real datasets
from `buildMapDatasets`. Its 10 tests click each checkbox and pick each select option. Each
control must send one update. The update must apply by layer ID to the newest datasets, change
only the named datasets, and leave its input unchanged. The tests also check the mixed state of
a group and the counts that the group shows.

`test/components/FieldCaptureAccountCard.test.tsx` replaces `useFieldCaptureAccount` with a
fixed state. Its 21 tests check the heading, fields, and submit label of each of the five
account modes. They also check which links and buttons each mode shows, which mode each button
selects, and the CILogon and submit actions. Further tests cover the setters, the required
fields, the busy state, the two messages, and the password hints.

| Component                 | Caught                                                                                                                                     | Equivalent                             | Not pinned                              |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------- | --------------------------------------- |
| `DatasetSelectionList`    | 7: layer ID match, stale state, index tile URL, VARI color scale, clip asset, group action, group state                                    | 0                                      | 1: the `stopPropagation` of each select |
| `FieldCaptureAccountCard` | 9: sign-up label, email field rule, busy state, recover action, CILogon action, password hint, email setter, error message, minimum length | 1: `aria-pressed` with `!== "sign-in"` | 0                                       |

Without `stopPropagation`, jsdom still sent no click from a select to the checkbox of its
label, so the tests cannot pin it. A browser check would have to cover it.

The two comparison scripts each checked one refactor against a baseline commit. The component
tests check the same behavior on every run, so we removed both scripts and the empty
`dev/regressions/frontend` folder.

The other React components still have only source-text checks. The TODO task that follows this
one gives them component tests.

## Part 4: the map controls

December 22, 2026. We gave six map controls component tests in Vitest. The suite now has 25
files and 201 tests, up from 19 files and 146 tests at `0419ab22f`.

| Component                 | Tests | What the tests check                                                                                                                |
| ------------------------- | ----- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `FeatureSelectionActions` | 5     | The group name, the button order, one handler for each button, and the extra class                                                  |
| `MapControlPanel`         | 5     | One open menu at a time, other disclosures kept, closed with no entry, and `disclosureAccordion` defaults and updates               |
| `ImageryControls`         | 13    | The title, count, status, source link, active-layer button, bulk updates, group and sort options, sort direction, and empty catalog |
| `BoundaryControls`        | 12    | The UGCS and block groups, counts, mixed state, one-boundary and group updates by feature ID, safe control IDs, and bulk updates    |
| `ActiveLayerStack`        | 12    | The reference rows, enabled layers in draw order, index and VARI labels, visibility, opacity, drop side, drop data, and drop target |
| `MapOverlayCard`          | 8     | The region name, collapse, handle name, saved position, clamp of a saved position, and a pointer drag inside the panel              |

The tests use the same STAC item helpers as the catalog record tests. We moved `cog`, the block
clip, and the item builder into `test/support/stacFixtures.ts`, and both older tests import
them.

jsdom has no `DragEvent`, `PointerEvent` fields, or pointer capture. The tests set `clientX`,
`clientY`, `button`, and `pointerId` on the event, and give the panel and card fixed sizes.

### Mutation check

[`mutate.py`](mutate.py) changes one line of a component, runs its test file, and restores the
file. Of [32 changes](mutations-slice1.json), the first run caught 29
([result](mutations-slice1-first-run.json)). The three misses were a splats menu that stayed
open when another menu opened, a card that could leave the panel on the left, and a second
pointer that ended the drag. We added those cases, and then the tests caught all 32.

### Source-text checks we removed

- `test_interactions.py`: the `MapControlPanel` disclosure checks, the imagery title, the
  imagery and boundary control checks, the `FeatureSelectionActions` checks, the
  `ActiveLayerStack` checks, the group and sort control checks, and the VARI label check.
- `test_splat_catalog.py`: the splats disclosure check.
- `test_catalog.py`: the two `MapOverlayCard` checks.

The checks that read `MapApp.tsx`, the hooks, the stylesheet, `SensorControls.tsx`, and
`DatasetSelectionList.tsx` stay. `test_deployment.py` reads six control files as one text to
check the shared UI imports, so it also stays.

Next: the field capture and Scout components, then the sensor components, then `MapApp`.

## Part 5: the field capture and Scout components

### GPS picker fix

The `GpsCoordinatePicker` test found a fault. The field record form starts with blank latitude
and longitude, and `Number("")` is 0. So the picker opened at 0° N, 0° E at zoom 15, in open
ocean, until the browser gave a GPS position. If the user refused location access, the map
stayed there. A blank field now counts as no coordinate, so the picker opens at the default
vineyard center, and a cleared field keeps the marker in place.

The picker test replaces `maplibre-gl` with fakes that record the map and marker calls. It
checks the start position, a click and a drop, the lock in Scout mode, the marker after new
form values, the reference layers on load, and the cleanup on unmount. Without the new guard,
the test fails. The nine picker source-text checks in `test_field_capture.py` went with it.

### Component tests

December 22, 2026. We gave eight field capture and Scout components component tests in Vitest.
With the picker test, the suite now has 34 files and 285 tests, up from 25 files and 201 tests
in Part 4.

| Component                     | Tests | What the tests check                                                                                                                                                                     |
| ----------------------------- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ScoutModeControls`           | 5     | The start and stop buttons, each recording kind, one recording at a time, the track count, the status, and the error                                                                     |
| `WorkspaceSection`            | 4     | The region name, the link from the toggle to the content, the open and closed states, and content kept while closed                                                                      |
| `ScoutRouteContext`           | 3     | The text for an empty route, the route fit with north at the top, and one point with no zero span                                                                                        |
| `FieldCaptureSubmissionForm`  | 14    | The standalone and session forms, the scope, type, severity, and visibility setters, the public warning, the text and coordinate fields, the picker props, the file list, and one submit |
| `ScoutRecordBrowser`          | 12    | The filter values and options, each filter key, the record list and selection, the order of the action and play buttons, playback, transcripts, and photo names                          |
| `ScoutRecordsPanel`           | 12    | The hook arguments, the filters, the admin owner filter, the error, the detail of a private, public, or deleted record, and no actions on the record of another user                     |
| `ScoutPublicMapControls`      | 9     | The hook arguments, the record count and status, the filters, the selection, the public summary with a short owner ID, a record with no source, and the error                            |
| `ScoutRecordRevisionControls` | 11    | The actions of a live and a deleted record, the edit form, a trimmed save, a blank note, delete and restore after confirmation, the busy state, the version list, and a failed request   |

Each test replaces the data hook of its component with a `vi.hoisted` state. The form test also
replaces the GPS picker, and the panel test replaces the revision controls, so each test checks
one component. `test/support/scoutFixtures.ts` builds Scout records and media.
`test/support/formFields.ts` finds a form control by its caption, because these forms put a
caption and its control in one label.

### Slice 2 mutation check

Of [36 changes](mutations-slice2.json), the first run caught 34
([result](mutations-slice2-first-run.json)). The two misses were a scope list that could not go
back to a standalone record, and a public record with no source that showed a blank source. We
added those cases, and then the tests caught all 36.

### Field capture source-text checks we removed

- The first test of `test_field_capture.py`: the `GpsCoordinatePicker` and `onPositionChange`
  checks, the file `accept` attribute, the optional `captureSessionId`, the standalone note
  text, the Scout mode and recording button labels, the "Your records" label, the
  `ScoutRouteContext` check, and the "Editable transcript" label. The test no longer reads four
  component files.
- The three checks of hook call arguments in the ownership tests of the submission form, the
  public Scout controls, and the private Scout panel.

The ownership tests stay. They check that each component imports its hook and has no state,
effects, or requests of its own. A behavior test cannot show where that code lives.

Next: the sensor, splat, timeline, and vegetation index components, then `MapApp` and
`FieldCaptureWorkspace`.

## Part 6: the sensor, splat, timeline, and index components

December 22, 2026. We gave nine more components component tests in Vitest. The suite now has 43
files and 359 tests, up from 34 files and 285 tests in Part 5.

| Component                   | Tests | What the tests check                                                                                                                                                                                                                               |
| --------------------------- | ----- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SensorControls`            | 16    | The counts, the history and ring actions, the block and type groups in numeric order, the mixed state, each update by feature ID, the bulk actions, the switch, the only button group, and the history buttons                                     |
| `SensorHistoryDialog`       | 17    | The modal, the measurement list and its failures, each read and the settings it shares, the aliases of a focus, the map reading and colors, statistic and interval changes, the earlier window, the eight-sensor limit, the close, and the cleanup |
| `SensorOverlayControls`     | 10    | The measurement and statistic choices, each selection they send, the load, chart-window, and error states, the legend, the block table in numeric order, and shared names                                                                          |
| `SensorHistoryChart`        | 6     | One canvas chart per mount, its resize and release, the UTC axis of the window, the unit, the series, the accessible description, and the tooltip                                                                                                  |
| `SensorObservationTable`    | 4     | The alias and device text, count, range, latest statistic, source time, final-interval warning, and the map value and color of each device                                                                                                         |
| `SensorOverlayLegend`       | 3     | The scale stops with their unit, one stop for equal values, and the no-reading color                                                                                                                                                               |
| `TimelineControl`           | 7     | The shown date in UTC, the slider for a selected, missing, or absent date, the date sent, the disabled slider, the labels by slider width, and the observer cleanup                                                                                |
| `SplatControls`             | 6     | The count, the message for each catalog state, the block groups, the viewer links in a new tab, and the menu ID                                                                                                                                    |
| `VegetationIndexHelpDialog` | 5     | The modal while open, one open under StrictMode, each index and its description, the close button, and a native close                                                                                                                              |

The sensor tests use the real chart and overlay models with literal histories. We moved the
summary and alias builders of the two sensor model tests into `test/support/sensorFixtures.ts`,
and both model tests now import them. jsdom has no `showModal`, `close`, or `ResizeObserver`.
`test/support/dialog.ts` adds the two dialog methods, and its `showModal` throws for an open
dialog, as a browser does. `test/support/resizeObserver.ts` lets a test report an element
width. The chart test replaces ECharts with a fake that records each call. A spy recorded no
call made while the module loaded, so the fake records the module list in a plain array.

Five tests read the one state update that a setter received. `test/support/stateUpdates.ts` now
holds that helper and one that checks an update left its input unchanged. The
`ImageryControls`, `BoundaryControls`, `DatasetSelectionList`, `SplatControls`, and
`SensorControls` tests use it.

### Slice 3 mutation check

Of the first [54 changes](mutations-slice3.json), the first run caught 53
([result](mutations-slice3-first-run.json)). The miss was an index guide that called
`showModal` on a dialog that was already open. React StrictMode, which the app uses, runs each
effect twice on mount, and a browser then throws. We added a StrictMode test to both dialogs
and a 55th change for the same guard in the history dialog. The tests then caught all 55.

### Sensor, splat, and timeline source-text checks we removed

- `test_deployment.py`: the four `TimelineControl` checks.
- `test_interactions.py`: the two `VegetationIndexHelpDialog` checks and the `ButtonGroup`
  check of `SensorControls`.
- `test_splat_catalog.py`: the three `SplatControls` checks. The test now checks that the map
  shows the menu and that the hook loads the catalog once.

The import checks in `test_catalog.py` and the shared UI import checks in `test_deployment.py`
stay.

## Part 7: the map page and the field workspace

December 22, 2026. We gave the two page components, `MapApp` and `FieldCaptureWorkspace`,
component tests in Vitest. The suite now has 45 files and 394 tests, up from 43 files and 359
tests in Part 6. Each component in `src` and `src/components` now has a component test. Only
the `main.tsx` entry point and the `components/ui` primitives have none.

| Component               | Tests | What the tests check                                                                                                                                                                                                                                                                                                                                                                                                |
| ----------------------- | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MapApp`                | 18    | The brand, the workspace link, and the menu order, the saved basemap and viewport, the state each map hook gets, the block shading for map clicks, the menu and Scout layer state, the active layers card and its place, the visibility routes and the bulk actions, the basemap menu, the timeline, the sensor history from the menu or a map click, the chart overlay, the device rings, and the vegetation guide |
| `FieldCaptureWorkspace` | 17    | The session check, the account card and the next session read, the user name or email, the map link, the body class, the Scout start and its failures, the panel state and its storage, the admin role, and the sign-out and its failures                                                                                                                                                                           |

Both pages join hooks and child components that have their own tests. The `MapApp` test
replaces its nine hooks and eleven child components with fakes. Each fake child records its
props and shows its title, its action, and its children. Each fake hook records its arguments.
The tests check what the page gives each part, then call the recorded callbacks and check the
page state that follows. The `FieldCaptureWorkspace` test replaces the auth client, the capture
API, Scout mode, and four child components, and keeps the real `WorkspaceSection`. A deferred
promise holds the Scout start open, so the test can check the busy button.

### Slice 4 mutation check

Of the [43 changes](mutations-slice4.json), 24 in `MapApp` and 19 in `FieldCaptureWorkspace`,
the first run caught 41 ([result](mutations-slice4-first-run.json)). Both misses were in
`MapApp`:

- A change made the sensor layer read its state from the layer display, not from the sensor
  switch. The fake layer display also showed the sensor layer as visible, so both sources gave
  the same answer. The routing test now gives the layer display a different answer.
- A change made the basemap button only open its menu. The test now clicks the button a second
  time and checks that the menu closes.

The tests then caught all 43.

### Map page and field workspace source-text checks we removed

- `test_field_capture.py`: ten checks of the workspace text, such as `createCaptureSession`,
  the Scout start label, the body class, and `currentUserId`, and the check of the account card
  callback. The checks that the workspace calls `authClient.useSession()` and
  `authClient.signOut()` stay.
- `test_catalog.py`: the scale control hook, `MapOverlayCard`, the saved card places, and the
  three hook call checks. The import checks and the check that `MapApp` does not use
  `MapScaleLegend` stay.
- `test_deployment.py`: the check that `MapApp` names `TimelineControl`.
- `test_interactions.py`: twelve checks of the workspace link, the active layers card, the
  basemap menu, the imagery sort state, and `VegetationIndexHelpDialog`. The header and menu
  class checks, the import checks, and the checks for removed text stay.
- `test_splat_catalog.py`: the `<SplatControls` check. The test now checks only that the hook
  loads the catalog once and marks the menu unavailable when the import fails.
