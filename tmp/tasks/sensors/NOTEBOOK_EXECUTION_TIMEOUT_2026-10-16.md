# Intermittent notebook execution timeout

The October 16 full repository gate fails on a sensor notebook test outside the RTK policy
slice. The exact unchanged test passes on its focused rerun. No notebook repair is claimed. No
test deadline, assertion, fixture, source code, or execution mode changed.

## Captured failure and control

The authoritative command was `direnv exec . make all`. Formatting, lint, type checks, frontend
build, JavaScript tests, and shell tests pass. The main Python suite stops after 4,297 passes
and thirty skips.
`tests/test_sensor_csv_analysis.py::test_notebook_runs_all_cells_and_writes_charts[True]`
exceeds its unchanged sixty-second subprocess deadline. The interrupted process had produced
charts and most tables. Its final manifest was absent. The full command exits two. The Dagster
phase did not run in this attempt.

The unchanged focused command uses the same direnv environment and warning-strict mode. It
passes in 50.33 seconds overall, with a 40.13-second test call. The host then reports load
averages of 349.08, 293.66, and 242.79. This observation does not prove that contention caused
the first timeout. The test executes the real generated notebook cell order in a fresh process
with its Hub path mode. Its fixture has one day of observations, while the notebook selects
January through August. No deterministic minimal failure or root cause has been established.

## Disposition

The source files and test remain unchanged. A repeatable timing diagnosis would expand beyond
the RTK policy slice. The root TODO records that separate work with the exact command and
symptom. An unchanged full gate rerun is required before the current runtime candidate can
qualify for rollout. A passing rerun does not close this intermittent notebook issue. The
evidence folder retains both the original red gate and the unchanged green focused control.

Future diagnosis must retain the existing deadline and output assertions. Capture bounded stage
timings under the failing conditions and identify the blocking stage. Compare scheduler
contention, preparation-worker timing, and chart or table output costs one variable at a time.
Keep unrelated local work and generated analysis data intact.
