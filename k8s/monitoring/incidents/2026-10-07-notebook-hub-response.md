# Notebook Hub response failure, October 7, 2026

We close this investigation by disposition on October 12. The existing YOLO and SAM3 profile
exclusion stays in place. No further network diagnosis or periodic retry is required for task
closeout. The response fault remains unproved as repaired. Reopen only for required node reuse
or new workload impact. Before removing the exclusion, verify normal-size authenticated Hub
responses and a fresh notebook restart on this node. See the
[closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/native-regional-and-notebook-closeout-2026-10-12.md).
The October 7 observations below retain their original outcomes.

The SAM3 restart on `nautilus-it-gpu05.fullerton.edu` passes CUDA, package checks, West
read-only mounts, and home persistence. The authenticated single-user API returns HTTP 500
after its 20-second Hub API timeout. The same check fails twice. The Hub logs the matching
`GET /hub/api/user` with HTTP 200 in about four milliseconds. Small health responses through
the Hub Service and direct Pod address pass. The network-access label remains present.

A controlled test uses the same temporary owner token, Pod, URL, and Hub response. The test
changes only the client's advertised TCP maximum segment size. Default connections time out
twice at four seconds. Connections with MSS 536 return HTTP 200, with 1,698 response bytes, in
14 and 72 milliseconds. The token is removed after the test. The Pod interface reports
MTU 8930. A separate small 404-byte response passes with both default and small MSS.

An earlier diagnostic accidentally requested `/hub/apiuser`. Its larger HTTP 404 response also
passes with small MSS and times out with default MSS. The corrected owner-token test above
establishes the same result on the actual authentication endpoint. Retain both traces.

These results establish a response failure that depends on TCP segment size on this node's path
to the current Hub. They do not identify the physical network fault or prove that the node
fails on every path. The maintained node registry now excludes this hostname only from the YOLO
and SAM3 notebook profiles. Existing workload exclusions retain their scope. Both GPU-affinity
branches keep West placement and the image's compute-capability requirement. No global node
exclusion, reduced resource request, or application TCP workaround is added.

The October 12 disposition closes the active review task while retaining the scoped exclusion.
Before removing the exclusion for required node reuse, verify normal-size authenticated Hub
responses and a fresh notebook restart. Compare the same request with a healthy control. Keep
the exclusion if small health requests pass but the authenticated response still fails.
Existing registry memberships and operational node-review controls remain unchanged. Physical
network repair remains outside tenant control.

Private evidence is in `tmp/west-file-acceptance-20261007/`, including the two single-user API
failures, Hub and server logs, Service and direct-Pod controls, both MSS comparisons,
temporary-token cleanup, and the scheduling regression.
