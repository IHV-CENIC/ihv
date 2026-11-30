# CVAT nginx liveness

The deployer checks nginx liveness on port 8080. Application readiness still uses
`/api/server/about`. A Redis stall can withdraw the backend endpoint while nginx remains live.

The regression failed against the original deployer and passed against the candidate. The
pinned chart comparison covered 38 objects. Only the nginx liveness handler changed. Kubernetes
admitted the isolated production patch in a server dry run. The Deployment uses Recreate and
allows eligible West nodes. The original production Pod remains in service.

A fresh read-only Job mounted both original claims on the current CVAT node. The first runtime
fixture reached its deadline before the image pull completed. The warm-node fixture used the
same image and no production volumes. It observed 29 HTTP 502 responses over 145 seconds.
Kubernetes recorded 12 readiness failures. Nginx recorded zero restarts.

- [Pinned chart comparison](render-proof.json)
- [Both original claim mounts](mount-readback.json)
- [Native nginx verification](native-proof.json)
