# Bounded Flux duplicate-row reproduction retry

Date: 2026-10-12. Parent: prevent native Flux duplicate rows during bulk history writes.

## Result

The user requests one retry after the first attempt fails before persistent creation.
Authentication discovery returns HTTP 200. Native Pod reads and server-side validation pass.
Two read-only reader Pods are created. Neither records a container start or reads the saved
workload. The first reader hits a backup-mount timeout. The changed-node fallback reaches its
three-minute deadline with `DeadlineExceeded`. The duplicate-row reproduction does not run. The
candidate remains unqualified, and the existing prevention task stays open.

Normal UID and resource-version guarded cleanup removes both readers, the immutable controls,
and the fixture NetworkPolicy. Final named readbacks prove all four objects absent. Production
controllers and Pods retain their identities and specifications. All original claim and Service
identities and specifications match. No requested production write, restart, build, rollout,
credential change, storage repair, node change, or forced deletion occurs. The verified
cache-drain mitigation remains unchanged.

## Production health exception

The complete preservation check rejects unchanged restart counts. The primary already has 244
restarts before this retry. The retained final comparison has 246 and reports it not Ready. The
standby keeps one restart and reports Ready. The production Pod and controller identities,
specifications, images, and probes remain unchanged. No source restart is requested here.

The captured previous-container log opens its store in about 16 seconds and starts its HTTP
listener. It later records subsystem shutdown without a captured panic. Source Pod events
report readiness and liveness timeouts on `/health`, then kubelet-triggered restarts. This
identifies the restart trigger, not the underlying response fault or a repair. Later retained
events continue the same sequence. Do not claim production health or restart preservation.

The retry creates a bounded primary-health recovery item because this has current service
impact. Compare loopback health with a healthy standby control before choosing a tenant-owned
repair. Keep probes, data, credentials, recovery archives, and source identity intact. Do not
start a broad node investigation or weaken health checks. Do not move or reuse the original
claim without verified writer shutdown. The duplicate-row prevention task remains separate.

## First reader

The reader uses the previously prepared immutable script and pinned Python runtime. It mounts
only `influx-backup` read-only, receives no database credentials, and mounts no service-account
token. A fixture-only NetworkPolicy denies ingress and egress. The Pod has one CPU, one GiB
memory, zero retries, and a 180-second deadline. Admission adds the namespace's default
ephemeral-storage settings. CPU and memory requests still equal their limits.

Pod UID `2f5a29b0-691d-444f-aef1-e85e9f0538f0` schedules on `node-2-6.sdsc.optiputer.net`. Its
recorded state remains `ContainerCreating` with no container ID or restart. The volume
attaches. Mounting then reports `DeadlineExceeded` and an existing operation for the same
volume. Evidence retains both events. These results prove this reader's mount failure, not its
cause or repair. Normal guarded deletion removes the never-started reader. No source claim is
deleted or detached by this slice.

## Changed-node fallback

The baseline retains a successful West metadata-backup Pod on `proc-01.ts.fresnostate.edu`.
That Pod mounted the same claim and exited zero. The fallback changes only this reader's
placement and its explicit one-GiB ephemeral-storage budget. Its UID is
`a7792f0e-acbd-4eb9-a7e0-25c7198267df`.

The fallback initially cannot schedule. A permitted node-list read identifies the existing
`nautilus.io/reservation=fresno:NoSchedule` taint. The successful backup Pod already tolerates
that reservation. A guarded patch adds the same `Exists` toleration to this reader only. Server
validation and readback pass. All other Pod specification fields match. The node and production
scheduling rules remain unchanged.

The fallback schedules and reports start time `18:57:46 UTC`. Its container remains in
`ContainerCreating`. The terminal readback reports `Failed` with `DeadlineExceeded` and no
recorded container ID or restart. The three-minute budget ends this path. No additional node,
mount, image-pull, or platform investigation follows. Normal guarded cleanup removes it.

## Evidence and resume

No original duplicate capture or bulk-replay input is read during this retry. The earlier
record still points to the exact 25-file evidence set on the retained West backup claim. All
source claims remain intact. No data absence or loss is inferred from these mount results.

Resume with readable saved evidence or a verified alternate copy. Do not repeat the unchanged
mount attempts. Retrieve and verify the original workload before adapting it. Run that workload
against the pinned deployed candidate during real cache snapshots. Retain exact duplicate
checks, complete row parity, runtime identity, and trigger evidence. A settled query after
cache drain proves mitigation, not snapshot-time prevention.

The [first attempt](flux-reproduction-admission-2026-10-12.md) retains its failed validation
requests. The later 503 authentication observation does not prove those earlier requests'
internal cause. This retry records recovered access without claiming a platform repair.

## Repository scope and checks

The owned slice contains TODO, changelog, engine guidance, and this retry record. It adds no
runtime source, persistent configuration, new investigation, or retry timer. The unrelated
Qdrant TODO deletion remains outside this slice and its staged patch. Documentation format,
Markdown, local links, prose, repository lint, and both immutable review axes must pass before
commit. No engine test passes because no engine test runs.

Private manifests, admission results, retained events, guarded patches, cleanup responses,
object readbacks, and preservation comparisons remain under:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-12-flux-reproduction-retry/`.
