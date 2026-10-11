# Recurring CVAT recovery capture

Date: 2026-10-11. Parent: add independent regional copies of CVAT cloud files and qualify
coordinated recovery.

Daily East capture is qualified and enabled at 06:47 UTC. The current matching point passes
independent full East readback, bundle decryption, member hashes, and native database/backend
restore. The first natural run is due October 12. This point's application drill remains open.
Central's unchanged HTTP 302 transfer stays on hold. No Central retry or service investigation
runs. The parent remains in progress.

## Matching capture and independent readback

The capture uses existing namespace Secrets and verified PostgreSQL TLS. It requires idle RQ
queues and unchanged database rows, MVCC identities, definitions, roles, sequences, backend
metadata, and current cloud versions. The backend source mount is read-only. Source writes and
application routing remain active.

The first Job stops before Python starts because BusyBox rejects the GNU timeout option. The
portable correction retains the 1,100-second command bound, fifteen-second kill grace,
1,200-second Job deadline, and zero retries. The original corrected Job completes at 13:32:07
UTC. Its UID is `b7d0196a-747f-430a-b224-0b0bc48f1753`.

The source interval is 13:27:55 through 13:29:38 UTC. Its unchanged point contains all 69 user
tables, complete roles, sequences, 25 backend files, and 217 cloud versions. Cloud bytes total
755,365,180. Independent East readback checks every pinned destination body, both receipts,
private ACLs, and anonymous denial. The 15,349,716-byte ciphertext matches its exact version
and SHA-256. The existing workstation identity decrypts it. All seven members and their
declared hashes pass. Plaintext stays in private temporary storage.

## Native restore

The first restore template receives a capability-admission denial before any Pod exists. A
UID/resource-version guard suspends and normally deletes that empty fixture. The corrected
fixture uses the previously admitted root-restore pattern on disposable volumes. It has no
source claim, S3 credentials, Service, or Kubernetes token. Its network policy denies all
traffic. The PostgreSQL listener and native TCP socket both verify loopback-only access.

PostgreSQL 18.6 tools render the complete captured custom dump for the stock 15.2 server. The
first conversion guard finds two unsupported session header commands instead of one and stops
before database import. Continuation uses the same original Job and Pod. It verifies identity,
the absent target database, and existing archive, role, and backend state. It removes only the
two `SET transaction_timeout = 0;` commands before the first schema object. Every remaining SQL
statement runs with `ON_ERROR_STOP`, including original owners and grants.

All 69 logical table hashes, all sequences, and complete normalized role definitions match. All
25 backend files match their hashes, numeric owners, modes, and nanosecond modification times.
The host verifies complete native proof bytes and SHA-256 before release. The original restore
Job, UID `d309ac23-1ad1-4290-b922-8a066330e4a3`, completes at 13:46:02 UTC. Both containers
exit zero. Normal guarded cleanup removes the fixture Job, Pod, and network policy. No fixture
claim exists. Application qualification remains false in both recovery receipts.

## Enablement and preservation

CronJob UID `cd041d28-fc76-4010-b14f-fb43540d42e1` retains its complete immutable code
dependency set. UID, resource-version, and complete-spec guards enable only its suspend flag.
Existing shared alerts gain the new failure, thirty-hour staleness, and deadline coverage. Live
Prometheus checks verify loaded, healthy rules and no firing alert for this CronJob.

All 52 original namespace claims retain identity and specification. Original CVAT controllers,
Services, and schedules match. Source credentials and object references remain unchanged. Keep
all exact destination versions. No pruning runs. The first natural outcome and a new
application drill remain separate gates. Do not wait for the future daily window.

## Validation and retained evidence

All 112 focused tests pass. The corrected final `make all` exits zero. It passes 5,097 main
tests and 148 Dagster tests, with 38 documented skips. Lint, type checks, and builds pass. The
registry omission found by the initial aggregate is corrected. Shell syntax, ShellCheck,
explicit source type checks, and prepared reviews pass. Final review reports and prose checks
are retained with the private evidence before commit. The immutable baseline excludes six
notebook changes and pre-existing TODO closed-row deletions.

Private verified evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-cvat-recurring-capture/`. The
archive retains ciphertext, source-preservation checks, exact-version receipts, native terminal
states, complete restore proof, enablement, and monitoring readback. Failed controls remain
available. The matching point can be recovered without a 1Password step.
