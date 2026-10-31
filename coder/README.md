# Coder on NRP

**[Coder endpoint](https://ihv-cenic-coder.nrp-nautilus.io/)** ·
[Deployment and access](#deploy-and-verify). Coder is intentionally off. The absent application
Deployment and HTTP 503 are expected and must not trigger application availability alerts.
PostgreSQL is also stopped. Its claims and configuration remain available for a future start.
Start Coder only when requested.

The October 13 health check found no firing Coder application alert. Stack health reports must
classify this endpoint as intentionally off and exclude the stopped database from
running-service checks. Use `make coder-verify` after deployment, not as an availability gate
while Coder is off.

The IHV Coder control plane uses the `ihv-cenic-coder` NRP namespace and endpoint
<https://ihv-cenic-coder.nrp-nautilus.io>. The base deployment uses path-based application
URLs, so it does not require a wildcard ingress exception.

## Deploy and Verify

Set `CODER_USER` and `CODER_EMAIL` in the ignored root `.env` file. Leave `CODER_PASS` empty on
the first run. The deploy script generates a 48-character random password, stores it in `.env`,
and changes that file to mode `0600`.

```bash
make coder-deploy
make coder-verify
make coder-status
```

When Coder will not be used, remove the Deployment object rather than merely scaling it to
zero. The Nautilus cleanup monitor warns based on the object age even with no replicas:

```bash
make coder-stop
```

This scales the PostgreSQL owner to zero and preserves its bound persistent volumes. Run
`make coder-deploy` to recreate the Coder Deployment later.

The deployment is idempotent. It performs these operations in order:

1. creates or reconciles a three-instance PostgreSQL 14 cluster on 10 GiB `linstor-igrok`
   volumes.
2. waits for the `Running` state of the PostgreSQL operator.
3. creates the required `coder-db-url` Secret with a TLS-required database URL.
4. installs Coder chart `2.35.4` with public ingress disabled and a temporary namespace-local
   ingress boundary.
5. checks the first-owner API through an authenticated Kubernetes port-forward bound to
   `127.0.0.1`. It creates the configured owner only for an uninitialized database.
6. enables public ingress only after initialization succeeds. A failure leaves public access
   blocked.

The initial owner credentials travel through the authenticated Kubernetes tunnel and local
loopback connection. They are never placed in command arguments or a Kubernetes Secret.
Temporary payloads are owner-readable only and are removed on exit. The operator-managed
PostgreSQL credentials and `coder-db-url` remain in Kubernetes. No credential values belong in
tracked files. Checked-in Helm values keep ingress disabled by default. Use the deploy script
to initialize and open the service in the required order.

The operator entrypoints share exact-key ignored-file and command validation through
`scripts/coder_runtime.sh`. Deployment-only wildcard admission, PostgreSQL readiness, Coder
rollout, and public-health polling live in `scripts/coder_deploy_readiness.sh`. `deploy.sh`
retains release, Secret, and bootstrap orchestration, while `verify.sh` consumes only the local
runtime owner before exercising the public API.

`make coder-verify` checks public health, performs an actual password login, verifies the owner
role, and revokes the resulting test session without printing the password or session token.

## NRP Exceptions and Wildcard Apps

NRP currently rejects the wildcard hostname with its `block-wildcard-ingress` admission rule.
Ask NRP support for all of the following for `ihv-cenic-coder`:

- an ingress wildcard exception for `*.ihv-cenic-coder.nrp-nautilus.io`.
- an `ssl-key` TLS Secret covering `ihv-cenic-coder.nrp-nautilus.io` and its wildcard child
  domain.
- a permanent-service exception to the normal two-week Deployment cleanup policy.

Describe the service as the persistent IHV CENIC Coder control plane for on-demand development
workspaces, with an ongoing service period. After NRP confirms both ingress and certificate
work, enable wildcard application URLs:

```bash
make coder-deploy-wildcard
```

The deploy script checks for `ssl-key` and performs a server-side wildcard policy dry run
before changing the Helm release. This prevents an unapproved overlay from partially updating
the live control plane.

## Maintained Files

- `values.yaml` is the live path-based NRP configuration.
- `values-wildcard.yaml` is the post-exception overlay.
- `k8s/postgres.yaml` owns the PostgreSQL operator resource.
- `scripts/coder_runtime.sh` owns shared command and ignored-environment-file mechanics.
- `scripts/coder_deploy_readiness.sh` owns bounded admission and readiness checks.
- `scripts/deploy.sh` reconciles the complete deployment and secrets.
- `scripts/stop.sh` removes the Coder Deployment and stops PostgreSQL through its operator.
- `scripts/verify.sh` proves health and owner authentication through the public endpoint.

When changing the Coder version, update `CHART_VERSION` in `scripts/deploy.sh`, render the Helm
chart, then run the deployment and verification targets.
