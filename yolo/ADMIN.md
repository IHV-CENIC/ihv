# CVAT administration

Only the project operator initializes server administrators and deployment credentials.
Ordinary accounts and organization roles are separate from Django superuser privileges. See
[the project administration policy](../ADMIN.md).

## Create the first server administrator

For an existing account, promote that account instead of creating a second login:

```bash
CVAT_ADMIN_EMAIL=YOUR_EXISTING_EMAIL bash yolo/scripts/promote_cvat_admin.sh
```

`CVAT_ADMIN_EMAIL` is the exact email on the existing active account. `NAMESPACE` selects
another deployment namespace. The script requires exactly one matching account. It adds server
administrator privileges without changing the password or personal organizations. The project
owner uses `ordingj@sonoma.edu`.

For a new installation without an account, use Django's interactive initializer. Run from an
operator terminal with authorized access to namespace `ihv-cenic`:

```bash
kubectl -n ihv-cenic exec -it deployment/cvat-backend-server -c cvat-backend -- python manage.py createsuperuser
```

The command prompts for username, email, and password. Use a unique administrator username and
keep the password in your password manager. Do not supply the password in an environment
assignment or command argument. The command rejects an existing username. It does not replace
an existing account.

This command targets the shared CVAT database. It is not a user-owned JupyterHub installation.
A Kubernetes identity with backend execution or database-owner access can bypass this
procedure. The permission restriction belongs at the production namespace, not in a wrapper
script.

Check existing privileged accounts before initializing another:

```bash
kubectl -n ihv-cenic exec deployment/cvat-backend-server -c cvat-backend -- python manage.py shell -c 'from django.contrib.auth import get_user_model; print(list(get_user_model().objects.filter(is_superuser=True).values("username", "is_active")))'
```

This prints account names and status, not passwords. Verify the intended account can sign in to
`https://cvat-ihv-cenic.nrp-nautilus.io/admin/`. Grant additional server administrator access
only through an explicit operator decision. Revoke privileged sessions when removing access.

## Registration and organizations

Keep ordinary CVAT registration enabled. Users can create a personal account and their own
organizations. Creating an organization makes the user its owner, not a server administrator.
It does not grant access to `IHVCENIC`, its cloud storage, or its tasks.

Membership in `IHVCENIC` is invitation-based. Its owner or a delegated maintainer approves
membership by sending an invitation. Do not auto-add all registered users or all users of an
email domain. A user must accept the invitation. Use the lowest organization role that supports
their work:

- Worker: assigned annotation work.
- Supervisor: task and review management without membership administration.
- Maintainer: can manage membership and cloud storage. Delegate this role deliberately.
- Owner: the organization creator and final project owner.

The deployment's organization slug is `IHVCENIC`; display names can include punctuation.
Organization roles do not grant Kubernetes access. Removing namespace membership must not
remove the person's CVAT account or their personal organization.

Before making a claim about isolation, verify it with a new ordinary account: it must be able
to register and create its own organization but must not see private `IHVCENIC` resources
before invitation. No temporary real-user invitation or account deletion is part of a read-only
audit.

## Runtime credentials

`deploy_cvat.sh` creates missing database/cache credentials and preserves existing ones. Do not
delete `cvat-postgres-secret`, `cvat-redis-secret`, `cvat-kvrocks-secret`, or retained regional
credentials to force initialization. The operator CLI uses `cvat-cli-access` and runs with the
authority of its configured CVAT user. Keep that Secret outside notebook access. Its
configurator deliberately revokes the previous dedicated token before replacing it.

The `jhub-hub-restart-email` Secret supplies SMTP settings for invitations and account links.
The Hugging Face token used to mirror SAM3 belongs to operator-controlled runtime Jobs, not
shared notebook users. Data-plane services must expose only their intended authenticated
application routes.

References: [CVAT organizations](https://docs.cvat.ai/docs/account_management/organization/)
and [CVAT user roles](https://docs.cvat.ai/docs/account_management/user-roles/).

## Signing-key recovery

The production signing key lives in the private CVAT backend key directory. Ordinary notebook
profiles must not mount that directory or the backend claim. The October 30 hardening rotated
the former shared key and verified that running CVAT rejects old signatures without fallback.
The operator rollback copy remains inside the private key directory with mode `0600`.

Before another rotation, inspect effective `DJANGO_SECRET_KEY` ownership and fallback settings.
Check which integrations depend on signed state. Generate the replacement inside the private
volume, write it atomically, and preserve file ownership. Reload only key-consuming backend and
worker deployments. Preserve inactive worker replica counts. Verify the running application
rejects an old test signature and accepts its current key. Check public health and the approved
administrator. Do not put a key value in a command argument, log, local report, or this guide.
Rotation invalidates old signed state and can require users to sign in again. It does not
replace account passwords or annotation data.
