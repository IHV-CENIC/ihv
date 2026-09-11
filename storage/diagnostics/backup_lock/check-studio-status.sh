#!/usr/bin/env bash
set -euo pipefail
ssh -i "$HOME/.ssh/id_ed25519_ihv_backup" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10 ihv@ihv-mac-studio.localdomain 'date -u; launchctl list com.ihv.ihv-upload-bisync; tail -3 Library/Logs/ihv/ihv-upload-bisync.log; cat "Library/Application Support/IHV/nightly-upload-state.json"'
