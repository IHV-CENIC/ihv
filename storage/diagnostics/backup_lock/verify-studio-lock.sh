#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
set -a
source "$HOME/.config/ihv/upload.env"
set +a
cd "${1:-/Users/ihv/ihv-backup-lock-20260906/source}"
python3 - <<'PY'
import os
from uuid import uuid4
from storage.scripts.locks.s3_operation_lock_stores import AwsCliOperationLockStore
from storage.scripts.locks.s3_operation_lock import acquire_operation_lock, release_operation_lock
store=AwsCliOperationLockStore(bucket='ihv-cenic',key='IHV_UPLOAD/_coordination/media-inventory.lock',endpoint_url=os.environ['S3_ENDPOINT_URL'])
assert store.read('diagnostic-absent-20260906') is None
print('PASS: exact missing-key reproduction returns absent')
store=AwsCliOperationLockStore(bucket='ihv-cenic',key='IHV_UPLOAD/_coordination/diagnostic-'+str(uuid4()),endpoint_url=os.environ['S3_ENDPOINT_URL'])
lease=None
try:
    lease=acquire_operation_lock(store,operation='diagnostic',owner='backup-lock-repair',wait_seconds=30,lease_seconds=120,poll_seconds=1)
    assert store.read(lease.token)['token']==lease.token
    assert release_operation_lock(store,lease.token)
    assert store.read(lease.token) is None
    assert store.list()==[]
    lease=None
    print('PASS: isolated create/list/acquire/read/release and post-release read')
finally:
    if lease is not None:
        release_operation_lock(store,lease.token)
PY
