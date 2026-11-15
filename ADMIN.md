# Project administration

This guide is for project operators and namespace administrators. Public and ordinary
application access must not expose administrator passwords, Kubernetes tokens, storage writer
credentials, or private project files. Keep existing approved application administrators.

Ordinary users can register with CVAT and create their own organizations. Membership in
`IHVCENIC` requires an invitation approved by its owner or a delegated maintainer. Organization
ownership is not server administration. See [CVAT administration](yolo/ADMIN.md) and
[JupyterHub administration](notebooks/ADMIN.md).

This file contains procedures and credential names, never credential values. A public copy of
these instructions must not be enough to initialize or take over an existing deployment. Access
restrictions must hold at the application and Kubernetes layers.

## Production access policy

The project production namespaces are `ihv-cenic`, `nrp-thingsboard`, and `ihv-cenic-coder`.
Coder remains intentionally stopped until requested. The approved Kubernetes operator identity
is `http://cilogon.org/serverE/users/415358`.

Namespace members retain their existing command and workload access. Namespace administrators
manage infrastructure credentials. Application sign-in keeps its existing institution, account,
or shared-key rules. An application login does not grant Kubernetes access.

NRP's current member `edit` role can read Secrets and control workloads. A person who can
execute inside a credential-bearing container can read that container's credentials. This is a
trusted-operator capability. The current namespace does not isolate credentials from those
members. Do not claim that removing a Secret-read rule alone provides that isolation.

The project-owned binding in
[k8s/rbac/ihv-cenic-admin-binding.yaml](k8s/rbac/ihv-cenic-admin-binding.yaml) selects the
exact operator identity. NRP manages the `nautilus-*` bindings and restores its group subjects.
Do not treat a patch to those bindings as access removal.

Do not remove project members or alter NRP-managed bindings as an application hardening step.
Public callers must not receive that infrastructure authority. Strong isolation from workload
operators needs a separate credential boundary, such as a dedicated service/build namespace.
That is a separate infrastructure change, not part of ordinary account setup.

## Audit effective access

Run from the repository root with the operator's current Kubernetes context:

```bash
./.venv/bin/python -m security.admin_access_audit \
  --output tmp/admin-access-audit.json
```

The defaults inspect all three project namespaces, external role bindings, and the effective
rules of their default service accounts. Member/admin group bindings remain observations, not
removal instructions. The `ihv-cenic` check also inspects the retired Nerfstudio notebook
account. `--namespace YOUR_NAMESPACE` replaces the defaults; repeat it for several namespaces.
`--owner YOUR_KUBERNETES_USER_ID` changes the expected operator for another installation.

The audit reads role bindings and authorization reviews. It never reads Secret values or
executes application code. It requires permission to inspect bindings and impersonate the
selected service accounts for authorization checks. An unavailable or incomplete check fails
closed. A passing report covers the selected bindings and identities. It does not prove NRP
group membership, application authorization, or all cross-namespace privileges.

Run it after deployment, access changes, or a platform reconciliation. Review new runtime
service accounts separately before granting them production access. A workload creator is a
trusted infrastructure identity, even when its Role has no explicit Secret read rule.

## Initialize credentials without exposing them

Use the platform's initialized state and the exact existing credential names before creating
anything. Preserve existing accounts and Secrets on repeated deployment. Initializers must
refuse an existing identity or credential unless an explicit rotation procedure is selected. Do
not publish an uninitialized first-owner or first-user endpoint to the Internet. Bootstrap
behind restricted ingress or through an authorized in-cluster operation first.

Store passwords in the operator's password manager. Keep runtime values in Kubernetes Secrets.
Do not put real values in Markdown, YAML examples, ConfigMaps, shell history, process
arguments, notebooks, job logs, shared media, or chat. Base64 encoding does not make a Secret
public-safe. Protect ignored local operator files with mode `0600`. Do not commit generated
manifests that contain Secret data.

For an externally issued one-value credential, this Bash example prompts without echo and
passes the value through standard input. Replace the namespace, Secret name, and key. It
creates a missing Secret and refuses to replace an existing one:

```bash
read -r -s -p "Credential value: " IHV_BOOTSTRAP_VALUE
printf '\n'
printf '%s' "${IHV_BOOTSTRAP_VALUE}" | kubectl -n YOUR_NAMESPACE create secret generic YOUR_SECRET_NAME --from-file=YOUR_KEY=/dev/stdin
unset IHV_BOOTSTRAP_VALUE
```

Use the component's initializer for generated database passwords and multi-key records.
Credential generation for production runtimes belongs in Kubernetes. A generic Secret copy must
not replace a component's ownership, schema, or rotation checks. Never enable shell tracing
while handling credentials.

## Component initialization and credential owners

| Component                       | Initialization and private credential owner                                                                                                                                                                                                                | Ordinary access                                                                                                      |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| CVAT                            | [CVAT ADMIN](yolo/ADMIN.md). The operator creates the first server administrator interactively. Deployment creates missing database/cache Secrets and preserves existing values.                                                                           | Public registration, personal organizations, and approved membership in `IHVCENIC`.                                  |
| JupyterHub                      | [Notebook ADMIN](notebooks/ADMIN.md). The CILogon registration owns the OAuth secret in `cilogon-oauth`. The Hub generates its proxy token. The sole admin identity is explicit in config and persisted role assignment.                                   | Approved institutional CILogon sign-in with no production Kubernetes token.                                          |
| Map sign-in and private records | [Map auth setup](map/README.md). `map-better-auth-runtime` owns application settings; the exact Secret references are in `map/k8s/better-auth.yaml`. CILogon uses `cilogon-oauth`. Review existing account roles through an authorized backend connection. | Verified ordinary accounts and owner-scoped records. Do not promote a signup or the first public user automatically. |
| PostGIS/pgSTAC                  | [Database setup](map/README.md). Preserve `map-postgis-credentials`, regional ownership and TLS. The read-role Job creates missing QGIS and pgSTAC credentials inside Kubernetes.                                                                          | Scoped read roles; never database owner credentials.                                                                 |
| ThingsBoard                     | [Runtime guide](sensors/thingsboard/README.md). Preserve the initialized tenant and operator-managed runtime/database Secrets. Initialize and change any upstream default administrator password before exposing a fresh installation.                     | Existing tenant/customer accounts, per-device tokens, and public dashboards.                                         |
| InfluxDB                        | [Runtime guide](sensors/influxdb/runtime/README.md). Preserve initialized metadata and scoped authorizations. Verify `/api/v2/setup` reports `allowed: false` on every public instance.                                                                    | Anonymous users use only the sanitized readings API. Raw reads require personal scoped tokens.                       |
| ChirpStack                      | [Operations guide](sensors/CHIRPSTACK.md). Keep archive and sink credentials on their documented runtime owners. Change upstream default administrator credentials before exposing a fresh installation.                                                   | Approved tenant roles and device integrations.                                                                       |
| S3 and shared storage           | [Storage guide](storage/README.md). Preserve the writer in `s3-credentials` and use separate read-only identities. WebDAV credentials remain Secret-backed.                                                                                                | Anonymous reads only for the configured public prefixes or explicitly scoped identities.                             |
| MCP                             | [MCP guide](../mcp/README.md). `ihv-mcp-api-key` protects retrieval. Reference sync uses its read-only storage identity.                                                                                                                                   | Authorized read-only search and fetch; no administrator or storage writer credential.                                |
| Coder                           | [Coder setup](../coder/README.md). The first-owner API is permitted only before initialization. Its ignored operator file holds the generated owner credential at mode `0600`. Keep the stopped runtime stopped.                                           | No public first-owner claim while uninitialized.                                                                     |
| Registry, builds and CI         | [CI guide](k8s/ci/README.md). Keep deploy and push credentials in their runtime Secrets or protected CI variables. Treat build/runtime Job creators as infrastructure operators.                                                                           | No production deploy tokens in personal notebooks or public build artifacts.                                         |

The table identifies maintained owners. It is not proof that every default password has been
rotated or that every service's application roles have been audited. Record those live checks
in [SECURITY.md](SECURITY.md). Keep unfinished verification in [TODO.md](TODO.md).

## Public raster serving and Dagster credentials

TiTiler serves anonymous readers only from `IHV/` and `IHV_UPLOAD/_unsorted/` in the
`ihv-cenic` bucket. It receives no S3 credentials and no Kubernetes service-account token. Its
request guard rejects private prefixes, local paths, unrelated hosts, and alternate resource
readers. Maintain these prefixes with the bucket's explicit public policy.

Dagster uses `map-dagster-runtime-credentials` and the `ihv_dagster_runtime` database login.
Initialize it with the operator Job before applying the Dagster workload configuration:

```bash
bash ingestion/dagster/scripts/configure_runtime_database.sh
```

The initializer generates or preserves its password inside Kubernetes. It grants runtime
storage, map catalog, and pgSTAC ingestion permissions without superuser or role-creation
rights. PostgreSQL `postgres` and the existing application owner remain separate administrator
identities. The runtime role cannot read the authentication schema or private field-capture
tables. Future schema migrations must preserve those limits.

## Rotation and compromise response

Restrict the access path before rotating a credential. Otherwise, a user with Secret read or
workload-creation access can read the replacement too. Inventory consumers, rotate at the
issuing service, update the exact Secret, and reload only those consumers that need it. Verify
the old credential fails and the new one works without printing either value.

Removing a notebook token mount or demoting an account does not revoke credentials already
copied from it. Treat previously exposed provider, storage, database, OAuth, registry, and
service credentials as rotation candidates. Do not rotate them blindly: keep the consumer
inventory, rollback requirements, and dependent services available. Revoke privileged sessions
and tokens issued to removed administrators as part of the application-specific procedure.

Primary references:
[Kubernetes RBAC practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/),
[Secret access practices](https://kubernetes.io/docs/concepts/security/secrets-good-practices/),
and [NRP membership](https://nrp.ai/documentation/userdocs/start/getting-started/).

## Private cluster services

Apply `k8s/networking/private-control-networkpolicies.yaml` to keep private control services
inside their project namespaces. Qdrant, Dagster, Nuclio, CVAT OPA, the model gateway and
shims, and NodeODM accept project workload traffic. Hub single-user Pods cannot call them
directly. Kafka and ZooKeeper accept traffic only from their own namespace. Public application
ingress and device-ingestion transports retain their existing authentication and routing.

For operator access, use an authenticated loopback tunnel. Replace the service name and ports
with the intended private service, for example Dagster:

```bash
kubectl -n ihv-cenic port-forward --address=127.0.0.1 service/map-dagster-webserver 3000:3000
```

Open `http://127.0.0.1:3000` while the tunnel runs. Namespace permissions authorize this
tunnel. Do not bind it to an external interface. These policies do not isolate credentials from
trusted namespace members who can execute commands in credential-bearing workloads.

The manual sensor history backfill Job uses `sensor-history-influx-read`, key `INFLUXDB_TOKEN`,
with the existing dedicated bucket-read authorization. It queries the protected primary route.
Provision this exact Secret with the hidden-input procedure before using the Job on another
installation. It has no public-token fallback. The SE01 reconciliation CLI requires
`INFLUXDB_READ_TOKEN`; `--influx-read-token-env` selects another private variable. Its optional
write credential remains separate in `INFLUXDB_TOKEN`.
