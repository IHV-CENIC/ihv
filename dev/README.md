# Development tools

Run these commands from the repository root. See
[regression comparisons](regressions/README.md) for source, prose, exception, and BM25 checks.
Keep generated reports and task notes in `tmp/`. Follow the
[task document lifecycle](TEMPORARY_FILES.md#task-documents) before adding a project guide.

## Developer Diagnostics

Developer-only diagnostics live under `dev/`.

Use `python3 -m dev.checks.check_sage_delivery` to verify recent H02A application records in
Sage's cloud store. The command checks a fixed two-minute window and exits nonzero for empty,
malformed, stale or incomplete results. Pass `--plugin` with an exact published image reference
to qualify a release. The JSON output contains counts, timestamps, response hashes and failure
categories. It does not retain sensor values or device identities. A passing readback proves
destination records, while an empty readback leaves the cause undetermined. It does not qualify
native runtime, restart or previous-writer shutdown gates. See
[Sage operations](../sage/README.md).

Use `python3 -m dev.tools.audit_python_maintainability` to rank large Python modules by direct
import fan-in. It also reports exact duplicate bodies, same-name similarity candidates, and
one-call forwarding wrappers across tracked first-party source. The audit excludes tests and
vendored or scratch trees by default. Pass `--include-tests` when test helpers are also in
scope.

`dev.tools.python_sources` owns Git discovery for the audit, Mypy, and the analysis commands.
The audit, Mypy, and the duplicate report omit missing files. The forwarding-family command
retains missing paths so reads fail. It excludes test directories at every depth.
Private-function and forwarder-reference scans count uses from tests and omit missing files.
The complexity scan can include root tests, excludes `.venv`, and skips files with filesystem
or syntax errors. The audit can also include root tests.

The Mypy gate separates caches by runtime and interpreter identity. This prevents native import
metadata from leaking between the main, Dagster, and GIS checks. The three checks run at the
same time, and their reports follow in that order. With a cold cache this takes 19 s instead of
30 s here, at a peak of 2.2 GB for the three processes. `MYPY_CACHE_DIR` selects the parent
cache directory. Its null-device setting still disables caching.

Set `GIS_PYTHON` to an installed interpreter with working `osgeo.ogr` bindings when the
project's base interpreter lacks them. The core virtual environment does not need a Python
upgrade. On this Mac, the November 6 qualification uses:

```sh
GIS_PYTHON=/opt/homebrew/bin/python3.15 make all
```

The GIS group retains native source analysis with `--follow-untyped-imports`. This cache repair
adds no source exclusions or diagnostic suppressions.

`dev.tools.python_source_facts` owns parsed module records, normalized function bodies, direct
forwarder facts, and the import reader. `imported_names` resolves relative imports and also
gives each name imported from a module, because that name can be a submodule. The
maintainability fan-in, the import-direction tests, and the image source-list test use it.
`dev.tools.source_closure` uses that reader to find the repository files that staged Python
code imports. The image source-list test and the Mac payload list test use it to keep each list
closed under imports. `normalized_python` gives a source's executable syntax without
docstrings, so `dev.checks.check_source_preservation` and
`dev.tools.document_python_definitions` can prove that a documentation edit left the code
unchanged. `renamed_tokens` numbers the names in a function body, so the cross-name scan can
compare two copies that differ only in their names. `tests/dev/tools/test_package_direction.py`
keeps `dev/tools` free of `dev.checks` imports. Maintainability scoring and report formatting
stay in `dev.tools.python_maintainability`. Strict queries raise source errors. Batch queries
collect them.

Direct forwarders keep lexical paths and immediate module or class scope. Full module facts
resolve paths and retain nested functions. `FunctionRecord` stays exported through the public
maintainability report interface.

Use `python3 -m dev.checks.check_emojis` to scan repo-owned text files for stray emoji
characters. The `dev.checks.emoji_scan` module owns the immutable scan request/result contract,
filesystem discovery, ignore policy, and text matching. The package command only parses flags
and renders terminal output.

The scan ignores `CHANGELOG.md` by default. That keeps the historical entry about removed emoji
characters from producing a false positive. The scan accepts repeatable `--ignore-path` globs
for narrower sweeps. It exits non-zero on any match and prints root-relative `path:line`
locations for each match.

Use `python3 -m dev.tools.document_python_definitions <mapping.json> <paths...>` to preview
docstrings for module-level definitions, or
`python3 -m dev.tools.format_python_literals <paths...>` to preview string literal wrapping.
Add `--apply` to write changes. Both commands validate all selected files before writing.
`dev.tools.source_edit_output` owns ordered diffs, UTF-8 writes, and the final count; a failed
write stops later writes but does not undo earlier writes. Both tools also support invocation
by filename without `PYTHONPATH`.

Use `python3 -m dev.tools.move_paths --map moves.txt` to move files and folders, for example
when a folder splits into subfolders or gets a new name. Each map line holds `OLD NEW`. A line
whose paths end with `/` moves a whole folder, and the new name can differ only in letter case,
such as `GIS/` to `gis/`. The tool moves the paths and rewrites these tracked references:

- imports, and the names that imports bind to a renamed module. The tool reads only absolute
  imports. Ruff rule TID252 rejects relative imports, so each import names its full repository
  path, such as `ingestion.gps.gps_sampling`
- dotted names in strings, `mock.patch` targets, and `-m` commands
- `from PACKAGE import A, B` lists outside Python code, such as a `python -c` command. A list
  whose names now live in different packages becomes one statement for each package, and the
  tool prints a `check` line for it.
- repository paths in lists, CI rules, Dockerfiles, and tests, also below an image root such as
  `/workspace/`, and in a Dockerfile below a build-context folder such as `runtime/`
- a Dockerfile `COPY` whose destination mirrors the old folder, which splits by new folder
- `Path(__file__)` paths to a folder above the file or to a file near it
- the `$(dirname "$0")/../..` chain of a moved shell script to the repository root, which gets
  the `..` count of its new folder
- paths that Python code joins from two or more string parts, such as
  `REPO_ROOT / "gis" / "kmz"`
- relative Markdown paths and links, and bare file and module names that a document or
  docstring quotes. A quoted module name stays bare only for a module in the quoting file's own
  package. Any other module gets its complete name, such as
  `ingestion.dagster.upload_watcher.sensor`.

Each rule reads the original text, so no rule rewrites the output of another rule. A line that
already names the new path, such as a note that records the move, keeps its old path. Below an
absolute folder such as `/app/`, a path that ends at a moved folder follows the move only in a
shell, Make, Docker, CI, or list file. In code, such a path can be a URL route, such as
`/dense-video/yolo/`, so it keeps its name. A `.list` file whose lines were sorted is sorted
again. The tool leaves `CHANGELOG.md`, `tmp/`, the recorded audits in
`tests/fixtures/operational_evidence/`, and the image qualifications in
`tests/fixtures/weather-gov-image-entrypoints.json` unchanged, because they record the past. A
qualification names the module that one image digest contained. After a move, qualify the new
image and add its entry. The tool also leaves its own code and tests unchanged, because they
name example moves. Add `--dry-run` to list the files it would rewrite. An import that must
split on a line with other code stops the move before any change. The tool prints a `check`
line for each `__file__` use it could not follow, each import that keeps an old module name,
and each line that still holds an old name. A source-text assertion on an old name can pass
without checking anything, so review each `check` line. After a move, run `ruff format` on the
rewritten Python files and prettier on the rewritten Markdown. The tool does not change the Git
index.

Use `python3 -m dev.tools.shared_commit` to commit our own changes from a private index when
other sessions work in the same checkout. It takes whole paths and only our hunks of `TODO.md`
and `CHANGELOG.md`. [GIT.md](../GIT.md#shared-checkout) shows its use.

Use `python3 -m dev.tools.tmp_audit` to report stale content in `tmp/` and in the session
scratchpads, and to plan and apply its deletion.
[dev/TEMPORARY_FILES.md](TEMPORARY_FILES.md#cleanup) gives the steps.

Use `python3 -m dev.tools.check_commit lint test` to run make targets on a clean worktree of a
commit. [GIT.md](../GIT.md#before-a-push) shows when. The checks share the Mypy cache
`.mypy_cache/check-commit`, so `lint` after the first check takes about 26 s instead of 45 s.

Use `python3 -m dev.tools.pipeline wait --commit REV` to wait for the pipeline of a push on
`main`. A later push cancels the checks, and the wait then follows the newer pipeline. When a
job fails, the wait prints the end of its trace. `trace --job ID` prints a job trace without
terminal codes. `digest --pipeline ID` prints each published image with its digest. Each read
uses `glab api` on NRP. Git reads the remote of `main`, with `origin` as the default for a new
clone without a tracking branch. For MCP, pass `--repo ../mcp --image NAME` to `wait`.
[GIT.md](../GIT.md#push) shows when.

## Project skills

Claude Code loads our project skills from `.claude/skills/<name>/SKILL.md` in each session in
this checkout. The skills serve `coder` and `mcp` as much as this repository. Each of them
tracks the link `.claude/skills` to `../../ihv/.claude/skills`, so a session there loads the
same files from this checkout. A session that adds the other folders lists each skill once. A
skill names each repository that it acts on, and runs its tools from this checkout.

We keep these skills out of `~/.claude/skills`. A personal skill takes precedence over a
project skill with the same name, so a personal copy would hide each edit here.

The `skills/ihv/` folder of our skills repository, `gitlab.nrp-nautilus.io/ordingj/joe-skills`,
keeps a copy of each one. Change a skill here first. Then run
`npm run sync-ihv -- /path/to/ihv` in the skills repository. Review the copy and run
`npm run check` there. Use `npm run check-ihv -- /path/to/ihv` to compare the files without
changing them. Run `npm run test-ihv-scenarios -- /path/to/ihv` for the failure cases. In a
skill, name a file of this repository as a path in a code span, such as `TESTING.md`. That
check fails on a relative link, because the link does not resolve in that repository.

## Code index and orphan report

We keep facts about our Python, TypeScript, and shell code in JSON Lines files, so a script or
`grep` can read them. Run both commands from the repository root:

```sh
python3 -m dev.analysis.code_index
python3 -m dev.analysis.orphans
```

`dev/analysis/analysis.toml` holds the settings of both commands, and
`dev/analysis/settings.py` reads them. `dev/analysis/records.py` holds the formats of the files
and the options that each command shares. The commands write to `tmp/analysis/`, which Git
ignores, so each run makes new files. They read the tracked first-party files that
`dev.tools.python_sources` selects, with the tests. A tracked notebook is a module that runs
from top to bottom. Its IPython lines and its `%%` cells in other languages, such as `%%bash`,
stay blank, so its line numbers count the lines of its code cells.

`code_index` writes three files:

- `symbols.jsonl`: one record for each module, class, function, and method. A record holds its
  `symbol_id`, such as `pkg.mod:Class.method`, and its `kind`, `file`, `start_line`,
  `end_line`, `signature`, `docstring`, `decorators`, `source_hash`, and `code_hash`. A
  decorator that the module imports has the name of its import, so `@fixture` after
  `from pytest import fixture` is `pytest.fixture`. The `source_hash` hashes its lines. The
  `code_hash` hashes the syntax tree without the format, the comments, and the statements that
  are only a string, such as docstrings. When one body defines a name again, as a property
  setter does, the later definition adds `@` and its line to its ID, and `variant_of` names the
  first ID. `mentions` counts the name in other tracked files, without the change logs.
- `references.jsonl`: one record for each reference, with `caller`, `callee`, `kind`, `file`,
  and `line`. The records of the kind `call` are the call graph, with recursive calls. The
  callee `?.name` is an attribute of an object of unknown type, so it can be any symbol with
  that name. A text file, such as a Dockerfile, is the caller `text:<path>`.
- `manifest.json`: the schema version, the commit, the counts, and the files that did not
  parse. The command exits 1 when a file does not parse, and `orphans` stops when the schema
  version is not its own.

The index resolves a name through imports, re-exports, `self`, and our base classes. It also
reads module names, Python and shell paths, `module:name` targets, and `from X import Y` lines
in the configured text files, such as Dockerfiles, manifests, shell scripts, and Makefiles. A
name in a text file can start in the folder of that file or in a folder above it, because a
container often runs from the folder of its code. Such a folder match counts only when each
part of the name resolves, so the file name `dagster.yaml` does not name the package
`ingestion.dagster`. A text file names modules and symbols, so a name in it never becomes a
`?.name` callee.

A tracked symlink to a folder is a second name for that folder, as Python imports through it.
`vision/label_studio` names `vision/label-studio/tools`, so `vision.label_studio.tiles`
resolves to `vision.label-studio.tools.tiles`. A path through the link, such as
`vision/label_studio/tiles.py` in a text file, names the file in that folder. A link to a file,
to the repository root, or to a place outside the repository names nothing. So does a link with
an absolute target, because it names a folder on one machine only.

The `dependents` setting names the other repositories that import our code, such as `../mcp`.
Each path is relative to the main checkout, so a linked worktree in another folder reads the
same repository. The index reads the imports of their tracked Python files. Each file is a
caller `text:<repository>/<path>`, so the orphan report starts from it as from one of our text
files. A configured path without a Git repository is a failure of the index.

The `languages` setting selects the languages that the index reads. Without it, the index reads
Python only. With `typescript`, `dev/analysis/typescript_symbols.py` reads the tracked `.ts`
and `.tsx` files that the `include` list of each project in `[typescript]` names. It runs
`dev/analysis/typescript_facts.mjs` with Node one time. That script parses each file with the
TypeScript parser that Prettier bundles, so it needs only the root `node_modules`.

A TypeScript file is a module, such as `map.frontend.src.main` for `map/frontend/src/main.tsx`.
Each top-level declaration is a symbol, such as `map.frontend.src.MapApp:MapApp`, with the kind
`function`, `class`, `variable`, or `type`. Each method of a top-level class is a symbol of the
kind `method`, such as `map.frontend.src.sensorHistory:SensorHistoryClient.summaries`. As in
Python, a second declaration of one name, such as a setter after its getter, adds `@` and its
line to the ID, and its `variant_of` names the first. The records have the same fields as the
Python records. The JSDoc of a symbol is its `docstring`, and the first JSDoc of a file belongs
to the module. The `bases` of a class are the class that it extends and the types that it
implements, such as `MapLibre.IControl`. The fields for Python only, such as `decorators`, are
empty. The index resolves relative imports, the `paths` aliases of the `tsconfig.json`,
re-exports, namespace members such as `math.double`, and `import("./x")`. Each import statement
is an `import` reference to its module. The code of a method is the caller of the names that it
uses. `this.name` in a class resolves to its method. Another member, such as
`client.summaries`, is a `?.name` callee when a method has that name. The `entrypoints` of
`[typescript]` are the files that a host loads, such as `src/main.tsx` from `index.html`. Their
exports count as used, as Vite uses the default export of its config. A configured project
without a `tsconfig.json`, an entry file outside the projects, and a file that does not parse
are failures of the index.

With `shell`, `dev/analysis/shell_symbols.py` reads each tracked `.sh` file and each tracked
file without a suffix whose first line runs a shell, such as `.githooks/pre-commit`. A script
is a module, and its path is its ID, such as `k8s/jobs/manifest_rendering.sh`. Each function is
a symbol of the kind `function`, such as
`k8s/jobs/manifest_rendering.sh:render_placeholder_template`. The comment lines above a
function are its `docstring`, and the first comment lines of a script belong to the module. A
script that Git keeps with the executable mode runs as a program. The reader skips the braces
in quotes, substitutions, and here-documents. A function body that does not end is a failure of
the index.

A path that ends in `.sh` names a script, as a path that ends in `.py` names a module. A path
in the argument of `source` or `.` is an `import`. So is the path of a ShellCheck directive
such as `# shellcheck source=./lib.sh`, because it names the script that `source "${lib}"`
loads. Another path is a `call`. A path after `${here}/` or `$(dirname "$0")/` names a script
beside the caller first. A Python string, a Dockerfile, or a manifest that names a script
reaches it in the same way. A word that names a function is a `call`, also in a string such as
`trap 'cleanup' EXIT`. The function is the one in the same script. Else it is in the scripts
that the script sources, and else in another script that sourcing links to it, because a
library can call a function of the script that loads it. A script stays a text file, so its
Python references keep the caller `text:<path>`. The duplicate report does not compare shell
functions.

`orphans` writes `orphans.jsonl`. An entrypoint of production code is a module with a
`__main__` guard, a module that does work on import, an executable shell script, or a module or
symbol that a text file names. The entrypoints of the test suite are the files that pytest or
Vitest collects and the `test_*.sh` scripts that `make test` runs, with the test names that the
settings list. A test class also runs the test methods that it inherits. A framework calls some
functions by itself, such as a function with the decorator `app.get`, a `pytest_*` hook, or
`setup_method`, and the settings list them. A TypeScript class reaches its `constructor`. Each
record names the outermost symbol of an orphan tree and counts the `members` below it:

- `unreachable`: no entrypoint reaches the symbol.
- `test-only`: only the test suite reaches this production code.

The `confidence` is `high` when no other tracked file names the symbol, else `medium`.
`dead_callers` lists the unreachable symbols whose references resolve to it. The index knows
the type of an object in two places only: `self` is its class, and a Python parameter with an
annotation of our class, such as `box: Box`, is that class. So `box.size()` reaches `Box.size`
and not each `size`. An attribute call on an object of unknown type keeps each symbol with that
name in the language of the caller live, and it is not a dead caller. An annotation of another
type, such as `Any` or `Path`, tells nothing. A `Protocol` still reaches each method with the
name, and so does a typed call for the symbols of the test suite, because a test fake often has
the methods of our class without its base. An orphan is a candidate to check, not a symbol to
delete.

### Duplicate report

Run the duplicate report after `code_index`:

```sh
python3 -m dev.analysis.duplicates
```

It writes `tmp/analysis/duplicates.jsonl`, with one record for each group of functions that
have equal or near-equal bodies. It compares the Python functions, then the TypeScript
functions and methods of the files of the index. A Python function never links to a TypeScript
function. The `[duplicates]` settings set the limits, and `include_tests` adds the test files.
By default the report reads production code only. `compare_functions` of
`dev.tools.python_maintainability` finds three kinds of links between two functions:

- `exact`: the bodies are equal without their docstrings, comments, and format.
- `same-name`: the functions have one name and near-equal bodies.
- `cross-name`: the functions have other names and near-equal bodies. Stricter limits apply.

The cross-name scan compares each pair two times. The second comparison numbers the names in
each body in the order of first use, and keeps keywords, builtins, and attributes. A TypeScript
body comes from `typescript_facts.mjs` without its format and comments: its tokens are the
nodes of its tree, and its renamed tokens keep the properties and the globals of Node. So two
copies that differ only in their names score 1.0. A pair links when one of the comparisons
passes, with the higher score. The first comparison keeps a pair whose statements moved,
because a move changes the order of first use.

A body of one statement is left out. A function never links to a function nested in it, because
the body of the outer function holds the inner one. A group is a connected set of links, so a
chain of near pairs can join two members that are not near. Each record holds a `group_id`, the
`kind` `exact` or `similar`, the `size`, the `score` of the weakest link, the `members`, and
the `pairs`. A member has its `symbol_id` and lines from the index, a `body_hash`, and its
number of `tokens`. A pair has `left`, `right`, `score`, and `match`.

The `group_id` is a hash of the sorted member symbol IDs. It stays when a member moves in its
file. It changes when a member joins or leaves the group, or moves to another module. The
command stops when a function of a group is not in the index. Then run `code_index` again. A
group is a candidate to review, not code to merge.

### Review batches and decisions

`dev/analysis/decisions.jsonl` is our tracked log of review decisions. A decision about an
orphan stays settled until the category of the orphan or the `code_hash` of the symbol changes.
Then a later review does not decide it again, and an edit of only a docstring, a comment, or
the format does not reopen it. Each command checks each line of the log when it reads it. A
line that is not a decision of a known report stops the command with exit code 2, the file, and
the line number. A settings file without one of its tables also stops each command with exit
code 2 and the name of the table.

```sh
python3 -m dev.analysis.review_batches
python3 -m dev.analysis.decisions record 'pkg.mod:name' --decision remove --reason 'EVIDENCE'
python3 -m dev.analysis.decisions approve 'pkg.mod:name'
python3 -m dev.analysis.decisions summary
```

`review_batches` writes `tmp/analysis/review/orphans-*.md` for the orphans that no decision
settles. A batch holds at most `batch_size` orphans and keeps the orphans of one folder
together. Each entry shows the facts, the test files that reach the orphan, its source, and the
command that records a decision. The decisions are `keep`, `remove`, `move`, `wire`, and
`fix-index`. Each decision starts as `proposed`. A `remove`, `move`, `wire`, or `fix-index`
decision waits for our approval before the code changes. `approve` refuses a decision whose
orphan changed after the review. It also refuses an orphan that left the report, because it
cannot check its facts. When we approved a change before it landed but did not log it, give
`--closed`. That option accepts only a closed code change whose decision is still `proposed`.
`summary` writes `tmp/analysis/decisions.md` with the decisions and the counts of the pending,
changed, and closed orphans, of the closed code changes without an approval in the log, and of
the decisions that wait for our approval. Git merges the log with the `union` driver, so the
lines of two clones stay.

A decision about a duplicate keys on one member of a group. Give `--report duplicates` to
`record` and `approve`. The subject is the member `symbol_id`, and the decision stays settled
while the member keeps its `body_hash`. A new member of the group does not reopen it, because
the group ID is not a key. The decisions are `keep`, `merge`, and `fix-index`. The reason of a
`merge` decision names the shared function. A `merge` or `fix-index` decision waits for our
approval. `summary` writes one section for each report that has a file in `tmp/analysis/`.

A move gives code a new symbol ID, and its decision carries over by default. `summary`,
`approve`, and `review_batches` read the log through `current_decisions`. The decision of a
subject that the index no longer holds carries to a current subject without a decision when the
`code_hash` of the orphan, or the `body_hash` of the member, matches. The match must be one
such decision and one such subject. The subject takes the decision with `carried_from` and the
old facts, so a fact that the move changed, such as the category, makes it pending again. A
subject that left the report but stays in the index keeps its decision. A carried `remove`
waits for our approval again, because the same code can come back after a removal. `approve`
writes a carried decision under its new ID, and `summary` counts the current subjects with a
carried decision. A rename changes the `code_hash` of an orphan, so its decision does not
carry.

`review_batches` also writes `tmp/analysis/review/duplicates-*.md` when `duplicates.jsonl` is
there. A batch holds whole groups with at most `batch_size` pending members. A group never
splits, so a larger group is a batch by itself. Each group shows all its members with their
latest decisions and the links between them. Each pending member then has an entry with its
facts, its source, and the command that records a decision.

## Image dependency installers

Each installer holds its own version and SHA-256 pin and refuses arguments. A Dockerfile copies
the installer and runs it with no arguments, so a pin update changes one file and the input
hash of every image that copies it. `tests/dev/test_container_build_contracts.py` checks that
no Dockerfile that runs an installer repeats its pin. A Dockerfile that cannot reach
`dev/install/` may repeat a pin only with the same value. The Splat trainer does this for the
AWS CLI, because it builds from its own folder.

- `install_exiftool.sh`: installs the pinned, checksum-verified ExifTool source release for
  service-image builds. The Dagster, unsorted-media sorter, and I360 MediaSDK images share this
  owner. Its `exiftool_version` and `exiftool_sha256` lines are the one ExifTool pin of the
  three images, so an update changes one file. It downloads from CPAN, then from BackPAN, which
  keeps every CPAN release. SourceForge and exiftool.org keep only recent releases, so a pin
  there stops working. Pin a production release, which CPAN has. A development release is only
  on exiftool.org and SourceForge, so the installer cannot download it.

  Run `python3 -m dev.tools.check_exiftool_pin` to compare the pin with the newest CPAN
  production release. When CPAN has a newer one, the command prints its version, its SHA-256,
  and the ExifTool change notes since our pin. We read the notes for tags that our code reads,
  such as GPS, dates, and DJI or Insta360 tracks, before we update the pin. The command exits 1
  when the pin is not a CPAN production release with the same SHA-256.

- `install_aws_cli.sh`: installs the pinned, checksum-verified AWS CLI v2 archive for the
  active Linux architecture. The Dagster, unsorted-media sorter, and COLMAP runner images share
  this owner. It installs with `--update`, so it also replaces an AWS CLI that a base image
  ships.

- `install_rclone.sh`: installs the pinned, checksum-verified upstream rclone binary for the
  active Linux architecture instead of relying on lagging distribution packages.

- `install_npm.sh`: installs the pinned npm release over the npm that the Node base image
  ships. The frontend and better-auth images share this owner.

`constraints/` holds the Python package versions that two images must share. Each file names
its two images in a comment. Both images copy the file into their source list and install with
`pip -c`, and their requirements files name those packages with no version. So one edit moves
both images.

- `yolo.txt`: the YOLO JupyterHub image trains models that the YOLO26 CVAT shim serves.
- `sam3.txt`: the SAM3 JupyterHub image runs the semantic launcher's GPU Jobs, and the SAM3
  CVAT shim runs the same model.
- `influxdb.txt`: the sensor JupyterHub image and the InfluxDB runtime image read the same
  InfluxDB.

`tests/dev/test_python_pin_constraints.py` checks each pair. A new constraints file needs its
pair in that test. After a version change, we rebuild both images and update the
`expected_versions` of each notebook check Pod.

## Package versions

Tests check package versions by rule, not by value.
`tests/dev/test_container_dependency_pins.py` reads each `pip install` in our tracked
Dockerfiles, manifests, shell scripts, and Python files. Each package must name `==` or `>=`,
or take its version from a copied requirements or constraints file. The rule leaves out
`tests/`, `tmp/`, and the SAM3 trial Jobs. Notebook cells install into a person's own kernel,
so the rule does not read `.ipynb` files.

Smaller rules check other versions. A build argument for a version, commit, or SHA-256 needs a
full value. Each kubectl copy matches the default in `k8s/runtime/kubectl_runtime.sh`. The
JupyterHub chart names a release, and the SAM3 mirror names a model commit. Other tests check
package names with `tests/support/python_pin_support.py`. So a version update changes its owner
file and no test.

## Image references

Our image digests stay in each manifest that uses them, so each manifest shows the exact build
that it runs. `python3 -m dev.tools.image_pins` keeps those copies and the third-party pins in
step.

- `report` lists our images with more than one digest in use, third-party tags with more than
  one digest, third-party images with more than one tag, and tag-only references whose tag has
  a digest in another file. A manifest can stay on the build that we qualified it with, so the
  report does not fail.
- `update NEW [--from OLD] [--dry-run]` rewrites references to `NEW`, which must name a digest.
  Without `--from`, it rewrites each reference with the name and tag of `NEW`. `OLD` can name a
  version, such as `rclone/rclone:1.75.0`, or one build, such as `…/ihv-operations@sha256:…`.
  The command prints each change and exits 1 when no reference matches.
- Helm values that split an image into `registry`, `repository` or `image`, `tag`, and `digest`
  keys count as one reference at the `tag` line, as in
  `vision/cvat/k8s/cvat-postgres-regional-source-values.yaml` and `k8s/ci/runner-values.yaml`.
  `update` rewrites the values in place, and the digest stays in the key that holds it: a
  filled `digest` key, or else the tag, as Bitnami charts write it.

```sh
python3 -m dev.tools.image_pins update rclone/rclone:1.75.0@sha256:<digest> --dry-run
```

The scan reads tracked files. It leaves out records of the past and tests: CHANGELOG files,
`tmp/`, the SAM3 trial Jobs in `vision/k8s/sam3-i360-p-*`, Markdown, and `tests/`. A reference
must be one string on one line, because the scan does not join string parts. Tests check images
by rule, not by value. `tests/dev/test_image_pins.py` requires a digest on each image that a
file sets and one digest for each third-party tag. An image that a file sets is a YAML `image:`
or `*IMAGE:` value, also after an anchor name, a Dockerfile `FROM` image, or an image value in
Python, shell, or `.env` code. A Compose service that builds its image on the host keeps a
local tag. The upstream JupyterHub profiles in `notebooks/k8s/config.yaml` name dated snapshot
tags in `image_spec`, which is not an image field of the scan, and their test checks each
value. Other tests use `tests/support/image_pin_support.py` to require an image name, a version
family such as Python 3.14, and a digest. So an update changes deploy files and no test.

## Dependency audit

Each dependency stays on its newest stable release, unless a hold in
`dev/config/version-holds.json` gives a reason and a review date.
`python3 -m dev.tools.dependency_audit` compares our versions with their sources and reports
these kinds of findings:

| Kind            | Finding                                                                          |
| --------------- | -------------------------------------------------------------------------------- |
| `image`         | A newer tag of a third-party image in our major line, with the same variant      |
| `image-major`   | A newer major line of that variant, such as PostgreSQL 19 for our 16.9           |
| `image-source`  | An image name that moved, or an image whose newest tag lags the image it follows |
| `pypi`          | A `==` pin or an upper bound that leaves out the newest stable PyPI release      |
| `npm`           | A direct dependency whose locked version is behind the npm `latest` tag          |
| `vulnerability` | An installed distribution, a `==` pin, or an npm lock entry with an OSV advisory |
| `exiftool`      | The ExifTool pin is behind the newest CPAN production release                    |

The image check reads the references of `dev.tools.image_pins` and lists the tags of each
registry. A variant is the tag with each number and each Debian codename left out, so
`3.14.7-slim-trixie` and `3.15.3-slim-trixie` are one variant. The `images` entries of the
config name a stable line, such as the even minor line of nginx, and an upstream image to
follow. The `codenames` entries give the Debian release of each codename. Add a codename there
when Debian releases it as stable. OSV collects the PyPA and GitHub advisories that `pip-audit`
and `npm audit` read.

A hold names a `kind`, a `name`, a `reason`, a `review` date, and an optional `version`. It
covers the findings of its kind and name, or only the one current version when it names one. A
hold on a major line still lets the audit report each update in our line. An expired hold
covers nothing and fails the audit. The command exits 1 when a finding has no hold, a hold
expired, or a lookup failed. `--only KIND` runs one kind of check, and `--environment DIR` adds
the installed distributions of a Python environment to the OSV check.

```sh
python3 -m dev.tools.dependency_audit --environment .venv --environment map/.venv \
  --report /tmp/dependency-audit.json
```

A pipeline schedule with `IHV_SCHEDULE=dependency-audit` runs the `dependency-audit` job of
`.gitlab-ci.yml` with the same command. That pipeline runs no other job, and the job keeps its
report as an artifact for 90 days.

## GitLab HTTPS Push Helper

Use `gitlab_push_https.sh` to push this repo to the NRP GitLab project over HTTPS. It uses a
personal access token from `.env`.

```bash
# Create .env with GITLAB_URL, GITLAB_USER, and GITLAB_TOKEN.

VERIFY_ONLY=1 bash dev/scripts/gitlab_push_https.sh
BRANCH=<branch> bash dev/scripts/gitlab_push_https.sh
```

The expected project user is `ihv-cenic1`, so the remote resolves to:

```text
https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git
```

`VERIFY_ONLY=1` runs a push dry run for `BRANCH`, which defaults to the local `main` branch.
The dry run opens GitLab's push endpoint, skips local pre-push hooks, and sends no ref updates.
GitLab checks protected branch rules and server hooks when we send an actual update.

The helper and VS Code use separate credentials. The helper reads the token from `.env`. If
plain Git or VS Code reports a missing project, refresh the saved macOS Keychain credential for
`gitlab.nrp-nautilus.io`. Then reload the VS Code Git extension.
