# Runtime layer test saw macOS metadata entries once (December 15)

The full main suite at `acdc9b70` failed
`tests/splat/images/test_runtime_image.py::test_runtime_layer_holds_the_files_that_kaniko_would_copy`
once. The layer tar from `splat/images/stage_runtime_layer.sh` held 32 more entries than the 22
expected files, such as `/._opt` and `/opt/._splat`. Each one is a macOS AppleDouble file that
holds a `com.apple.provenance` attribute. [Failure](failure-acdc9b70.log)

The stager creates `rootfs/opt` itself, so the process that ran the stager added the attribute
to the folders that it made. The source files in the worktree have no extended attributes.

We could not reproduce the failure:

- The test passes alone and with 8 workers, in the main tree and in the baseline worktree.
- It passes under `make`, and a file made by a background shell has no attribute.
- `/usr/bin/tar` (bsdtar 3.5.3) writes no `._` entry for a file with a `com.example` or a
  `com.apple.quarantine` attribute, with or without `COPYFILE_DISABLE=1`.

Next step: if the test fails again, list the attributes of the stager output with `xattr -lr`
before the test removes it, and find the tar that ran. `COPYFILE_DISABLE=1` on the `tar` line
of the stager is a candidate fix, but we change the stager only after a reproduction shows that
it stops the entries.

It failed again on December 15 at about 3:50 PM PST, in a full main-suite run with 8 workers in
a slice worktree. Three tests failed. The output that we kept names two of them, both in
`tests/splat/images/test_runtime_image.py`: `test_runtime_layer_follows_copy_semantics` and
`test_runtime_layer_replaces_only_the_contents_of_its_output_folder`. We kept no failure text.
The next full run in the same worktree passed all 8,966 tests, and a folder run of
`tests/splat/images` with 8 workers passed. The failure comes only with full-suite load.

It failed a third time on December 16 at commit `9e38a80f`, in the closing full main-suite run
of the seventh simplify pass. The same three tests failed, and each layer tar held `._` entries
with a `com.apple.provenance` attribute. All three failures ran on one xdist worker, `gw4`. The
other 8,977 tests passed. The three tests passed alone and with 8 workers right after the run.
[Failure](failure-9e38a80f.log)

One worker that fails every runtime layer test points at state in that worker process, not at
the stager or the source files. A test that ran earlier on the same worker can leave that
state. Next step: on the next failure, read the order of the tests on the failing worker, for
example from `--report-log`, and list the stager output attributes with `xattr -lr`.

## Cause and fix (December 16)

The failure came twice more on December 16, in one process with no xdist worker. It came in a
new worktree at `57f3aec28` and in the slice 1 run of the pin work. A second run in each
worktree passed. So the cause is not state in one worker.

The stager copies with `cp -a`, which keeps extended attributes on macOS. macOS tar then writes
an AppleDouble `._` entry for each file or folder with an attribute. macOS tags some new files
with `com.apple.provenance`, so the entries came and went.

The new test `test_runtime_layer_holds_no_macos_metadata_entries` sets an attribute on one
source file. It failed with 5 `._` entries before the fix. The stager now runs tar with
`COPYFILE_DISABLE=1`, as `k8s_image_pack_context` does. Other tar builds ignore the variable.
After the fix, the test file passed, and three 8-worker runs of `tests/splat/images` passed.
