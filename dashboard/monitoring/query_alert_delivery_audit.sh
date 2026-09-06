#!/usr/bin/env bash
# Purpose: Query the durable alert-delivery audit as newest-first JSON Lines.
# Usage: ./dashboard/monitoring/query_alert_delivery_audit.sh [--since RFC3339] [--limit N]
# Environment: IHV_ALERT_AUDIT_NAMESPACE, _POSTGRES_RESOURCE, _SINCE, and _LIMIT set the
#   defaults that each flag overrides.
# Output: One JSON object per line, newest first.
# Exit: 2 for an unknown flag, or for a limit outside 1 through 1000.

set -euo pipefail

namespace=${IHV_ALERT_AUDIT_NAMESPACE:-ihv-cenic}
postgres_resource=${IHV_ALERT_AUDIT_POSTGRES_RESOURCE:-statefulset/map-postgis}
since=${IHV_ALERT_AUDIT_SINCE:-1970-01-01T00:00:00Z}
limit=${IHV_ALERT_AUDIT_LIMIT:-100}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --since)
            since=$2
            shift 2
            ;;
        --limit)
            limit=$2
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [--since RFC3339] [--limit 1-1000]"
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 2
            ;;
    esac
done

if [[ ! $limit =~ ^[1-9][0-9]{0,3}$ ]] || ((limit > 1000)); then
    echo "--limit must be an integer from 1 through 1000" >&2
    exit 2
fi

read -r -d '' query <<'SQL' || true
select jsonb_build_object(
    'deliveryId', payload ->> 'deliveryId',
    'deliveryStatus', payload ->> 'deliveryStatus',
    'smtpAcceptedAt', payload ->> 'smtpAcceptedAt',
    'notificationKind', payload ->> 'notificationKind',
    'namespace', payload ->> 'namespace',
    'resourceType', payload ->> 'resourceType',
    'resourceName', payload ->> 'resourceName',
    'subject', payload ->> 'subject',
    'sender', payload ->> 'sender',
    'recipient', payload ->> 'recipient',
    'observedAt', payload ->> 'observedAt',
    'preparedAt', payload ->> 'preparedAt',
    'recordedAt', received_at,
    'updatedAt', updated_at
)::text
from chirpstack.events
where event_type = 'alert_delivery'
  and received_at >= :'audit_since'::timestamptz
order by received_at desc
limit :audit_limit;
SQL

printf '%s\n' "$query" | kubectl -n "$namespace" exec -i "$postgres_resource" -c postgis -- \
    psql \
    --no-psqlrc \
    --set=ON_ERROR_STOP=1 \
    --set=audit_since="$since" \
    --set=audit_limit="$limit" \
    --tuples-only \
    --no-align
