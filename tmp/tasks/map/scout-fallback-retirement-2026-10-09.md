# Scout fallback retirement verification: October 9

The temporary public Scout Deployment, Service, Ingress, and Pods are absent. Three public
reads after that observation returned HTTP 200 and matched the saved fallback response. The
response contains three events. Its normalized JSON SHA-256 is
`2402d143b819d391f75e2e35e8eee7c16d5e0b91cf5b502d92d6e5fab5cfaed5`.

Before the planned cutover, the direct canonical frontend proxy first returned HTTP 500. The
API log reported `psycopg2.InterfaceError: connection already closed`. A later read and three
consecutive checks returned HTTP 200 with exact fallback content parity. The cause remains
unknown. The record retains the failed response and API trace.

Both independent reviews cleared a staged retirement plan. It saved rollback manifests before
mutation and included bounded recovery for uncertain DELETE responses. When execution began,
the Ingress was already absent. The operation stopped before any DELETE. Fresh observations
also found the temporary Service and Deployment absent. The deletion actor and time were not
verified. This work verifies the resulting state and does not claim to have removed them.

The canonical frontend and API retain their original UIDs and complete specifications. Each has
one available replica. The canonical Ingress also retains its original UID and specification.
The maintained fallback manifest remains available. This check changes no database writer,
claim, or canonical resource. It does not prove continuous availability through the unobserved
deletion interval.

The retirement follow-up is closed. Broader Dagster GraphQL and notification-audit recovery
checks remain in the coordinated recovery task. A fresh canonical Scout error must reopen a
bounded current-failure check using the retained trace. Historical cause investigation does not
block this cleanup under the user's backlog closeout request.

See the
[outage record](../../../k8s/monitoring/incidents/2026-10-02-map-stac-readonly-recovery.md).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-scout-fallback-retirement`.
