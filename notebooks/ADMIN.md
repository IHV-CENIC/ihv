# JupyterHub administration

The shared Hub uses institutional CILogon sign-in. An ordinary notebook user is not a
production Kubernetes operator. Joseph Ording is the sole project Hub administrator. See
[the project administration policy](../ADMIN.md).

## Administrator identity and persisted roles

[config.yaml](k8s/config.yaml) lists the sole administrator in one place: the `users` list of
the `admin` role under `hub.loadRoles`. At each start, the Hub sets the members of the admin
role to exactly that list. It also clears the admin flag of every other user. Do not set
`admin_users`. The Hub merges it into the role and logs a warning at each start.

After applying the configuration, verify the Hub's database and API report only the approved
administrator. Remove or revoke privileged tokens and sessions from demoted accounts. Preserve
their ordinary login, home volumes, and notebook work. Platform operators remain privileged
outside this application policy.

The allowed institutional domains still control ordinary login. They do not grant admin status.
Do not add a whole institution to the administrator role.

## OAuth initialization

Create a CILogon client registration for the configured callback URL, with the `openid`,
`email`, and `org.cilogon.userinfo` scopes. The hub requests exactly these scopes, so a new
OAuthenticator default cannot ask for one that the client lacks. Keep the client secret in the
`cilogon-oauth` Secret under key `client-secret`. Use the hidden-input procedure in
[ADMIN.md](../ADMIN.md#initialize-credentials-without-exposing-them). Do not paste the value
into a shell command, notebook, YAML file, or this guide.

The chart generates the Hub proxy token. Preserve existing Hub storage and Secrets during
upgrades. We apply reviewed values with the command in
[the operations guide](README.md#jupyterhub-operations).

## Notebook credentials and Job submission

Notebook Pods must not mount production service-account tokens. The global KubeSpawner setting
disables token mounts, including the Nerfstudio profile. The retained `nerfstudio-notebook`
service account has no namespace Role permissions. Reapplying
[k8s/rbac/nerfstudio-notebook-access.yaml](../k8s/rbac/nerfstudio-notebook-access.yaml) keeps
those former grants revoked.

Direct arbitrary Job submission from an ordinary notebook is disabled. A user who can create
Jobs in production can mount its Secrets, even without Secret read permission. Run that work
through a launcher that we control or a separate research namespace without production
credentials. Do not restore the old Role to make a submission helper pass its preflight.

SAM3 notebooks do not receive the shared `huggingface-token` Secret. Use mirrored model files
when available. A user who needs gated Hub downloads must use their own provider account and a
personal token in their private home. Removing the old shared mount does not revoke copies of a
token already obtained. The former shared write token has been revoked at its issuer and
removed from Kubernetes. Do not restore it. Provision a new scoped operator read token only for
a specific private download workflow.

Ordinary notebooks mount only the explicitly public `IHV` and `IHV_UPLOAD/_unsorted`
subdirectories, read-only. They do not mount the shared-volume root, recovery directories, or
the CVAT backend claim, which contains server keys and private tasks. Keep credentials, private
account data, and operator configuration outside the public subdirectories. Users export their
authorized CVAT datasets into their own home directories.

## Verify after a change

Run the project authorization audit and check the Hub rollout:

```bash
./.venv/bin/python -m security.admin_access_audit --output tmp/admin-access-audit.json
kubectl -n ihv-cenic rollout status deployment/hub --timeout=120s
```

Inspect a newly spawned ordinary notebook Pod. Its effective service account must have no
production credential/workload permissions, and it must have no projected Kubernetes token or
shared provider-token volume. Keep image-pull credentials available only to the kubelet.
Existing notebook Pods need a controlled respawn if they retain an old token mount.

Reference:
[JupyterHub administrator-role guidance](https://jupyterhub.readthedocs.io/en/stable/reference/api/auth.html).
