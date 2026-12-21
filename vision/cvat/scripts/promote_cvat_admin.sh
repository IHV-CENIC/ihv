#!/usr/bin/env bash
set -euo pipefail
# Purpose: Promote exactly one existing active CVAT user without replacing its password.
# Usage: CVAT_ADMIN_EMAIL=YOUR_EXISTING_EMAIL bash vision/cvat/scripts/promote_cvat_admin.sh
# Environment: NAMESPACE selects the shared deployment namespace (default ihv-cenic).
# Side effects: Adds the Django staff/superuser flags and CVAT admin group to that account.
# Authorization: Requires operator execution access to the shared CVAT backend.
: "${CVAT_ADMIN_EMAIL:?Set the exact existing CVAT account email.}"
namespace="${NAMESPACE:-ihv-cenic}"
code='import json,os; from django.contrib.auth import get_user_model; from django.contrib.auth.models import Group; from django.db import transaction
email=os.environ["CVAT_ADMIN_EMAIL"]; users=get_user_model().objects
with transaction.atomic():
    matches=users.select_for_update().filter(email__iexact=email)
    if matches.count()!=1: raise SystemExit("Expected exactly one existing account")
    user=matches.get()
    if not user.is_active: raise SystemExit("Account must be active")
    group=Group.objects.get(name="admin")
    user.is_staff=True; user.is_superuser=True
    user.save(update_fields=["is_staff","is_superuser"]); user.groups.add(group)
print(json.dumps({"email":user.email,"is_superuser":user.is_superuser,"is_staff":user.is_staff,"password_changed":False}))'
kubectl -n "$namespace" exec deployment/cvat-backend-server -c cvat-backend -- \
  env CVAT_ADMIN_EMAIL="$CVAT_ADMIN_EMAIL" python manage.py shell -c "$code"
