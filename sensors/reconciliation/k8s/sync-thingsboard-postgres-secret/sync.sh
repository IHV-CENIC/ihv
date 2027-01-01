#!/bin/sh
# Copy the ThingsBoard PostgreSQL user and password into the reconciliation Secret of
# ihv-cenic. The Job in job.yaml runs this file.
set -e
umask 077
source_secret=thingsboard-native-postgres-app
target_secret=thingsboard-reconciliation-postgres
username="$(kubectl -n nrp-thingsboard get secret "$source_secret" -o jsonpath='{.data.username}')"
password="$(kubectl -n nrp-thingsboard get secret "$source_secret" -o jsonpath='{.data.password}')"
test -n "$username"
test -n "$password"
printf '{"data":{"TB_PG_USER":"%s","TB_PG_PASSWORD":"%s"}}' \
  "$username" "$password" >/tmp/secret-patch.json
kubectl -n ihv-cenic patch secret "$target_secret" \
  --type merge --patch-file /tmp/secret-patch.json >/dev/null
rm -f /tmp/secret-patch.json
printf 'synchronized=%s source_namespace=%s target_namespace=%s\n' \
  "$target_secret" nrp-thingsboard ihv-cenic
