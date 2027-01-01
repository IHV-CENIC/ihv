#!/bin/sh
# Fill each empty read-only credential Secret with a new random password, inside the
# cluster. The init container of the Job in job.yaml runs this file.
set -e
umask 077
random_hex() {
  od -An -N32 -tx1 /dev/urandom | tr -d ' \n'
}
qgis_secret=map-postgis-readonly-credentials
if [ -z "$(kubectl get secret "$qgis_secret" -o jsonpath='{.data.POSTGRES_PASSWORD}')" ]; then
  qgis_user="$(printf %s ihv_map_readonly | base64)"
  qgis_password="$(random_hex | base64)"
  database="$(printf %s ihv-cenic | base64)"
  printf '{"data":{"POSTGRES_USER":"%s","POSTGRES_PASSWORD":"%s","POSTGRES_DB":"%s"}}' \
    "$qgis_user" "$qgis_password" "$database" >/tmp/qgis-secret.json
  kubectl patch secret "$qgis_secret" --type merge \
    --patch-file /tmp/qgis-secret.json >/dev/null
fi
pgstac_secret=map-pgstac-readonly-credentials
if [ -z "$(kubectl get secret "$pgstac_secret" -o jsonpath='{.data.PGPASSWORD}')" ]; then
  pgstac_user="$(printf %s ihv_pgstac_readonly | base64)"
  pgstac_password="$(random_hex | base64)"
  database="$(printf %s ihv-cenic | base64)"
  printf '{"data":{"PGUSER":"%s","PGPASSWORD":"%s","PGDATABASE":"%s"}}' \
    "$pgstac_user" "$pgstac_password" "$database" >/tmp/pgstac-secret.json
  kubectl patch secret "$pgstac_secret" --type merge \
    --patch-file /tmp/pgstac-secret.json >/dev/null
fi
rm -f /tmp/qgis-secret.json /tmp/pgstac-secret.json
printf 'read-only credential Secrets are present\n'
