#!/usr/bin/env bash
set -euo pipefail
{
cat <<'REMOTE'
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
set -a
source "$HOME/.config/ihv/upload.env"
set +a
python3 - <<'PYREMOTE'
REMOTE
cat ingestion/diagnostics/legacy_sorting/inventory.py
printf '\nPYREMOTE\n'
} | ssh -i "$HOME/.ssh/id_ed25519_ihv_backup" -o IdentitiesOnly=yes -o BatchMode=yes ihv@ihv-mac-studio.localdomain bash > tmp/legacy-sorting-audit-20260906/inventory.json
