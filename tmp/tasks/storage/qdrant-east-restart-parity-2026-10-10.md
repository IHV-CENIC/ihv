# Qdrant bounded restart-parity attempt

## Result

The retained East claim starts normally without snapshot access. Complete restart parity
remains open. One bounded scan reaches its 20-second HTTP limit on the first 256-point page.
The scan produces no complete hash or completed page. No retry or node investigation runs.

Source Qdrant and MCP controllers, production routing, and all 52 original claim identities and
specifications match. Both temporary Pods and the scanner Job are absent. The durable East
claim remains with no current Pod consumer. Production West routing stays intact.

## Operation

The [original staging record](qdrant-east-durable-staging-2026-10-09.md) retains bootstrap
parity for all 18,587 point IDs, vectors, and payloads. Its combined hash is
`f549b9eeb27c6fedd59fa9c958b348d1d5ff6c9539b5db35c44fb5e5dd6874c1`. This attempt seeks complete
parity after normal restart from that same claim.

Fresh guards find retained claim UID `1828baf7-d748-426c-b326-4291b63369fc` Bound with no
consumer. The prior restart Pod has a retained terminal exit-zero receipt before deletion. The
operation review first finds that receipt missing from its packet. The corrected packet
includes the actual terminal container watch. Both review axes pass the corrected operation.

Pod UID `98583b0c-4f04-4a5f-a240-7bf707821f75` uses the existing immutable Qdrant image. It
starts from retained storage with no snapshot or init container. It has no API token. Its
labels do not match the production Service. A later single observation finds it Ready.
Readiness does not prove complete data parity.

The token-free scanner Job uses the current immutable MCP image with no PVC or secret mount. It
checks collection count, configuration, aliases, and payload indexes against the saved baseline
before scrolling. Those assertions pass before the first page request times out. The scanner
requests complete IDs, vectors, and payloads. It has a 480-second execution limit, 20 seconds
per HTTP request, a fixed page-count bound, and a 540-second Job deadline. Its retry limit is
zero. It must match the complete canonical hash and saved query before success. The first page
times out, so no complete-parity or saved-query success is claimed.

## Cleanup and remaining gates

Native UID and resource-version guarded deletion removes only the owned Pod and scanner Job.
The retained watch records Qdrant container exit code 137 at `2026-10-10T07:42:49Z`, then
deletion. This proves the owned process stopped. It does not qualify a clean shutdown. An
initial cleanup assertion expects exit zero and fails. The record retains the actual exit and
keeps clean shutdown open. No forced deletion, finalizer change, or replacement Pod occurs.

Require bounded complete restart parity from the existing claim before production handoff. Do
not restore a snapshot over this claim. Preserve both failed complete-scan receipts. Qualify a
complete read method and clean shutdown without an exhaustive node investigation. Production
routing, exclusive-writer handoff, later-write reconciliation, and West return stay open. The
older unreachable-writer shutdown is a separate requirement.

Evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-qdrant-restart-parity`. It
includes exact requests, native logs, terminal watches, complete source guards, and failed scan
receipts. The prior full bootstrap result remains valid for its recorded snapshot. The retained
claim's current complete parity remains unqualified.
