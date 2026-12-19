# Queued GitLab CI release inputs

The maintained planner ran from clean local commit `42e3d8a3`. All five image names and input
hashes match the approved release plans at `4a532714`. The original commit is an ancestor of
the current checkout. The release can keep that anchor and its existing receipt verifier.

Five matching fixture receipts passed. For each image, the verifier rejected changed inputs, a
different pipeline commit, a different registry repository, a mutable tag, and an unfinished
build. The 25 rejected cases made no registry writes.

At 05:37 UTC, GitLab still did not contain the release anchor on main. The last write dry run
still failed during macOS Keychain retrieval. Publish through GitLab CI after write access
returns. Verify its immutable receipts before rollout.

- [Current image plans and prior input hashes](release-context-comparison.json)
- [Receipt fixture results](receipt-fixture-results.json)
- [GitLab branch and write checks](combined-release-status.json) and
  [write dry run](gitlab-write-recheck.json)
