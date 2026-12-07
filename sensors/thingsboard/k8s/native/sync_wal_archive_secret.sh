#!/usr/bin/env bash
# Copy the two S3 keys that WAL archiving needs from ihv-cenic/s3-credentials into
# nrp-thingsboard/thingsboard-wal-archive-s3. The script prints no key value. A server-side
# apply keeps the values out of the last-applied annotation. Run it again after the source
# keys change.
set -euo pipefail

keys=(AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY)
source_json="$(kubectl -n ihv-cenic get secret s3-credentials -o json)"
for key in "${keys[@]}"; do
    if ! jq -e --arg key "${key}" '.data[$key] != null' <<<"${source_json}" >/dev/null; then
        echo "ihv-cenic/s3-credentials has no ${key}. The script changed no secret." >&2
        exit 1
    fi
done
jq '{
    apiVersion: "v1", kind: "Secret", type: "Opaque",
    metadata: {
        name: "thingsboard-wal-archive-s3",
        namespace: "nrp-thingsboard",
        labels: {"app.kubernetes.io/part-of": "thingsboard-native"}
    },
    data: (.data | with_entries(select(.key | IN($ARGS.positional[]))))
}' --args "${keys[@]}" <<<"${source_json}" |
    kubectl apply --server-side --field-manager=ihv-wal-archive -f -
