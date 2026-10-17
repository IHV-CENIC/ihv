# Scene resource configuration

The scene environment now loads twelve resource defaults from one shared configuration file.
The selected scene profile loads first. Its existing override flag still decides whether
profile values replace exported values. Defaults fill missing values without loading unrelated
path or image defaults from the full scene configuration.

The existing rendering owner passes those values through both submission modes. Local COLMAP
and trainer templates accept CPU, memory, and scratch-storage selections. The server runner
accepts its own CPU and memory and passes eight child quantities through its environment. The
runner program reads those environment values when it emits child Jobs. No new wrapper or
adapter is added. Removing the shared defaults would restore literals across three templates
and the inline server program.

Current defaults, GPU behavior, stage order, and scoped Job operations stay unchanged. Local
scratch-storage settings apply only to the local templates. Server children retain their
existing absence of those requests. The separate artifact-upload template remains outside this
slice and stays under the broader task.

The controls invoke the real public submitter with a strict Kubernetes fake. Server controls
also execute the actual rendered runner program and capture both child manifests. No control
uses a real cluster. Both default controls pass on the original source. All eight profile and
precedence controls fail there. The corrected focused route passes all 31 checks. The initial
ratio check supplies a wildcard as an explicit file and scans nothing. A new negative control
exposes that gap in all ten cases. The corrected call selects the capture directory. All ten
cases then pass both the policy limit and a stricter limit that must report violations. The
existing resource-ratio owner now checks every captured manifest.

Both local default Jobs and both server child Jobs match every frozen parsed field. The runner
adds only eight environment fields and replaces its eight corresponding literal quantities.
After those intended changes are normalized, all its legacy parsed fields match. GPU resource
presence and local-only scratch storage remain part of that proof.

Two test-harness lines initially fail the length check. Splitting adjacent string literals
corrects lint without changing the normalized test program. The owned renderer also receives
its existing formatter output. Apart from the twelve resource pairs, its bytes match the
formatted immutable baseline. The first full gate passes before the ratio correction. The final
full gate also passes: 5,500 tests pass, eight are skipped, and all 148 Dagster checks pass.
Formatting, lint, type checks, and builds pass. Both independent reviews accept the frozen
snapshot with no findings. Native scene qualification remains open. No application resource
changes.

Validation uses a checkout at the slice baseline with only the owned changes. Concurrent GIS
and sensor edits remain excluded. The shared checkout gate stops during formatting. Its log
confirms both unrelated JSON files remain unchanged. Python formatting does not run there.
