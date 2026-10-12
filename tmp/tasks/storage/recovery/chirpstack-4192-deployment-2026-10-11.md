# ChirpStack 4.19.2 deployment closeout

The production ChirpStack server now uses 4.19.2 with the qualified DevStatus and MQTT 5
session-expiry repairs. The exact running image is
`sha256:f874a3de9723efac50093d67572a8512bfca8a033930d4495528277f18dcfd66`. The tag is
`ihv/chirpstack:4.19.2-ihv.1`. Container
`df7cd75694008ae806a4fb657ee76cccc7ccdf3de8ec884aec5e50e565be9841` starts on October 12 at
03:13:57.732096637 UTC.

## Production evidence

A fresh 4,243,610-byte encrypted core backup passes complete independent readback and
authenticated decryption with the existing recovery identity. Native custom catalog validation
passes. No plaintext dump is retained. The original Compose files and old image remain
available for rollback.

The deployment changes only the ChirpStack image in the resolved Compose config. It restarts
only that service with the existing archive overlay. Application environment values and the
configuration mount match the original service. The running binary reports `chirpstack 4.19.2`.
Its successful MQTT connection triggers a fresh command-topic subscription. Startup contains no
error lines. The native UI returns HTTP 200.

A read-only PostgreSQL integration query finds seven uplinks stored since this container
started. The newest row is at 03:14:29.756783 UTC. This proves fresh native traffic and storage
after the upgrade. It does not qualify all original clients or complete regional outage
recovery.

All nine other Compose containers retain their identities, image IDs, running states, and start
times. These include PostgreSQL, Redis, both brokers, both gateway bridges, the archive,
replay, and REST API. The live database remains PostgreSQL 14. Its qualified 18.6 fixture is
not a production database migration.

## Retained failures and correction

The first backup read reaches its 40-second transport limit. Bounded segment reads retain every
complete segment and pass the full archive hash. Catalog inspection closes its input early,
which gives the decrypt pipe SIGPIPE. A separate full authenticated decrypt passes before
catalog inspection.

The first deployment starts the candidate and passes MQTT and UI checks. Its preservation guard
compares environment arrays by order and rejects them. The rollback restores the old image. The
corrected guard compares key/value pairs and still checks the exact mount and complete resolved
Compose config. The second attempt passes. Its retained comparison shows identical values,
different array order, and no differing keys. No failed evidence is overwritten.

## Validation and remaining work

The candidate slice passes four native regression tests, actual broker-restart recovery, and
full restored-core parity on PostgreSQL 18.6. Its repository gate passes 5,181 main tests and
148 Dagster tests with 38 documented skips. This deployment slice changes records only. Its
final authority is `make lint`. Independent Standards and Intent reviews cover the frozen
deployment records.

Complete original-client traffic, East recovery during a West outage, natural aged regional
pruning, and the live PostgreSQL upgrade remain open. Preserve the current writer, source data,
and existing rollback assets during those checks.

Private evidence lives in `../ihv-health-evidence/2026-10-11-chirpstack-4192-deployment` beside
the repository. It retains both deployment attempts, rollback, fresh encrypted backup,
independent readback, native startup, seven-row query, and all preservation results.
