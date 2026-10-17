# MCP image publication budget

The local budget correction passes its focused checks. Repository validation passes. Native
qualification remains pending. Application images stay at their current versions.

Pipeline 89463 builds commit `fc1379fe`. Its GPU publisher uploads a 4.24 GB compressed image.
One layer is 2.47 GB. The first attempt makes steady progress for one hour. It reaches the
limit at 15:36:06 UTC. Its last completed chunk is 2,080,374,784 bytes of that layer. The
second attempt reuses completed blobs but starts the unfinished layer again. The publisher has
zero container restarts. Retained progress lines contain no registry upload URLs or
credentials.

The red-capable loop runs the actual archive-publisher owner with a scaled healthy transfer.
One logical minute takes 1/30 second. One chunk takes 40 logical minutes. One chunk passes
under the original budget. The old budget stops two chunks with exit 124 after the first chunk.
The fixture changes only the packaged directory-publisher path and proves that change is exact.
It makes no registry or cluster requests.

The confirmed cause is the whole-upload attempt budget. Changing only the MCP budget to two
hours lets both controls pass. This matches the existing Splat CUDA publication budget. The
native builder still waits at most two hours. The Job deadline stays at four hours. CI limits,
request timeouts, retry policy, and cancellation owners remain unchanged. The publisher image
also stays the same. Hash checks retain those boundaries in `evidence/`.

All 35 focused publication and lifecycle checks pass. Both independent review axes accept the
frozen patch. The full repository gate passes with 5,417 tests and 148 Dagster tests. Eight
tests are skipped under their existing conditions. Formatting, lint, types, and builds pass.
The new commit and full 26-image pipeline remain open. The outer builder wait includes build
time and publication. The publisher can thus receive less than its full attempt budget. A local
green control does not qualify the live GPU image. Keep the original run and failure evidence.
