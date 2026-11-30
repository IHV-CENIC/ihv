# CVAT nginx liveness rollout

The fresh read-only Job mounted both original claims on `k8s-gpu-2.ucsc.edu`. The admitted
change kept the existing West affinity and added a temporary host guard. The replacement
selected that host and mounted the same claims.

The Deployment reached generation 32. It has one available replica. The replacement registered
the sole ready backend endpoint. Both public routes returned HTTP 200 three times. Nginx
registered zero restarts. The application readiness probe and resource budgets kept their prior
values.

Keep the temporary host guard until the next verified placement rollout. Removing it now would
recreate the only backend again. The Redis storage diagnosis remains open.

- [Fresh mount results](mount-readback.json)
- [Reviewed probe and host changes](review.json)
- [Replacement and public route proof](rollout-proof.json)
