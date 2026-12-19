# One rule for lint and format files (December 19)

Goal: each lint and format tool in `ihv`, `mcp`, and `coder` reads the same files. Times are
UTC.

## Decisions

On December 19 we chose these answers:

- Git decides what is ours: the files that git tracks. `.gitignore` keeps local tool output out
  of git. `.gitattributes` marks imported files with `ihv-lint-exclude`.
- A command generates the ignore lists of Prettier, Ruff, and markdownlint from `.gitignore`
  and `.gitattributes`. Lint fails when a list is stale.
- The task records under `tmp/`, the captured test fixtures, and the preserved parity report
  are ours. We format them once and check them like other docs.
- `coder` stays standalone. It uses the same pattern with its own tools, and `make lint-repos`
  in IHV audits all three repositories.

## Survey before the change

| Repo    | File choice                                                                                                   | Gap                                                                                                                           |
| ------- | ------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `ihv`   | Tracked files less `ihv-lint-exclude` for most tools. Prettier and Ruff scan the folder with their own lists. | `.prettierignore` skips 262 tracked files of ours and checks 1 marked file. Ruff skips the tracked Python files under `tmp/`. |
| `mcp`   | Tracked files less `ihv-lint-exclude`, since `2d5a22f`.                                                       | The hand-kept `.prettierignore` copies part of `.gitignore`.                                                                  |
| `coder` | Fixed paths: `scripts/*.sh` and `tests`.                                                                      | No Prettier and no markdownlint. A new folder is missed.                                                                      |

Prettier would change 95 of the 262 IHV files: 45 Markdown, 27 JSON, and 23 YAML files, all
under `tmp/tasks/`. No record pins the SHA-256 of any of them.

## Steps

- [x] Format the IHV task records once. Prettier changed the 95 files, and each of the 50 JSON
      and YAML files parses to the same data as before. The 45 Markdown files pass
      markdownlint. Ruff formatted 4 of the 10 tracked Python files under `tmp/`, and we
      wrapped 2 long docstring lines.
- [x] Add `dev/tools/lint_scope.py` with `write` and `check`, and wire IHV lint and format to
      tracked files. Before the change, `check` found 3 stale lists, 7 marks that matched no
      tracked file, and 264 Prettier disagreements: 225 task records, 35 test fixtures, 2
      sensor data files, and the parity report that Prettier skipped, and 1 marked
      `vision/trials` file that it read. Ruff had no disagreement. We removed the 7 marks,
      generated the lists, and replaced the hand-kept Ruff `exclude` list. Ruff now uses its
      default list, `.gitignore`, and the generated block. The check then passed. Prettier
      keeps JSONC trailing commas, so the generated `.markdownlint-cli2.jsonc` uses them.
- [x] Wire `mcp` to the generated lists and the check, in `mcp` commit `8f09b10`. Before, the
      check found its 3 lists stale and no tool disagreement. `mcp` lint now runs the check,
      and Prettier reads only `.prettierignore`. Ruff uses its default list and `.gitignore` in
      place of the hand-kept `exclude` list.
- [x] Give `coder` the same pattern and its own Prettier and markdownlint, in `coder` commit
      `d726018`. Its `package-lock.json` is the IHV lock under the name `coder`, so both use
      Prettier 3.9.6 and markdownlint-cli2 0.24.1. Prettier rewrapped `README.md` and
      `CHANGELOG.md`. The 4 YAML files parse to the same data as before. `coder` lint passed,
      and its 13 tests passed. IHV `make lint-repos` passed on the three new checkouts and
      failed on the old `mcp` and `coder` checkouts, with 3 stale lists in each.

## Checks

- IHV `make lint` passed. The full suite with `-W error` passed: 9161 passed and 9 skipped.
  `make test-dagster` passed: 291 tests.
- An earlier full run without `-W error` showed one fork `DeprecationWarning` in
  `tests/ingestion/workflows/test_splat_guided_matching.py`. It did not come back in that file
  alone, with 8 workers, or in the strict full run.
