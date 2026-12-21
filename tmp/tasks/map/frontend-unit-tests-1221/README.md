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
`verify_ui_records.cjs`, and we removed both. `verify_dataset_updates.cjs` and
`verify_account_copy.cjs` stay until part 3.

`dev/analysis/analysis.toml` marks `*.test.ts` and `*.test.tsx` files as test entry points.
Before that change, the index read the two test modules as production code, and the orphan
report listed both as unreachable. After it, the orphans stay at 37.

Vitest 5 writes the JSON reporter output to `map/frontend/.vitest/json/output.json` when no
`--outputFile` is given. `.gitignore` and the frontend image's `.dockerignore` leave that
folder out, and `dev/tools/lint_scope.py write` copied the rule to `.prettierignore` and the
markdownlint settings.
