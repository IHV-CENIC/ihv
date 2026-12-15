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
