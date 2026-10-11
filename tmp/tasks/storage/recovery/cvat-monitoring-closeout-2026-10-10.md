# CVAT regional monitoring closeout

Prometheus now monitors both CVAT replicas. The source guard checks its database identity,
original Pod UID, and writable state. The source password stays inside its container. No new
password or Secret is created. The restricted metrics role commits and reaches both replicas.

Fresh Prometheus reads verify both targets. Both scrapes succeed. Exporter errors and lag are
zero. WAL receivers are active. WAL size metrics are present.

The first read sees only East before Pacific discovery completes. The later read verifies both
regions.

The alerts lacked the required rule-selection label. The manifest now has `role: alert-rules`
and `team: ihv`. A focused test protects these labels. All six expressions return no failures
before activation. Prometheus then loads six alerts. All have healthy, inactive evaluations. No
outage is injected. Notification delivery is not tested.

The three original Pod UIDs match. The database identity stays unchanged. West remains
writable. Both copies remain in recovery. All five CVAT claim identities and specifications
match. Application routing, credentials, and database versions stay unchanged. Recovery drills
remain open.

All eight monitoring tests pass. Full lint and build pass. The full suite passes 5,067 main
tests and 148 Dagster tests. It retains 38 documented skips.

The private evidence archive is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-regional-monitoring`.
