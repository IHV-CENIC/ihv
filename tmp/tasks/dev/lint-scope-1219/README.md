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
- [ ] Add `dev/tools/lint_scope.py` with `write` and `check`, and wire IHV lint and format to
      tracked files.
- [ ] Wire `mcp` to the generated lists and the check.
- [ ] Give `coder` the same pattern and its own Prettier and markdownlint, and add
      `make lint-repos` to IHV.
