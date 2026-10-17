# Alert Audit Backup package revision

The image now pins age 1.3.2-r1. Every other Dockerfile byte remains unchanged. Native image
publication remains required. No application image is deployed.

Pipeline 89473 job 187056 fails in both native Pods because age 1.3.2-r0 is unavailable. Both
failures select age 1.3.2-r1 and reject the older exact pin. Retain both original logs and the
terminal Job identity under `evidence/`.

The pinned PostGIS image resolves to an amd64 manifest with Alpine 3.24.1 in its first layer.
Its package sources are the v3.24 main and community repositories. The CI runtime uses edge
repositories. The first control used those different repositories and does not qualify this
change. Retain it as an invalid control.

The corrected control uses the actual Dockerfile package arguments and verified v3.24 sources
in an isolated temporary apk database. Simulation reproduces the original age conflict in 2.703
seconds. Changing only the age revision resolves all four pinned packages in 2.895 seconds
without warnings. The temporary database is removed. Simulation installs no packages and does
not qualify the built image.

A new literal-pin unit assertion would duplicate the one-character edit. Use the actual package
resolution control and existing backup behavior, manifest, and build-context checks. The second
full repository gate passes; native publication remains required.

The first full gate fails in the already tracked three-second Job-watcher check after 5,284
passes and eight skips. This occurrence selects `observer-error`. The waiter and test sources
are unchanged. The original failed fixture has already been removed by temporary test cleanup.
Host load is high afterward, but its causal role is unproved. Preserve the original deadline
and assertions. The existing maintenance task stays open.

The exact unchanged watcher case passes alone in 1.24 seconds. The second full gate also passes
with the original deadline and assertions. These passes do not establish a repair of the
intermittent watcher failure.
