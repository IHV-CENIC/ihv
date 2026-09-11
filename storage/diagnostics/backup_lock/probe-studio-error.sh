#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
set -a
source "$HOME/.config/ihv/upload.env"
set +a
python3 - <<'PY'
import os, subprocess
base=['aws','--endpoint-url',os.environ['S3_ENDPOINT_URL'],'s3api','get-object','--bucket','ihv-cenic','--key','IHV_UPLOAD/_coordination/media-inventory.lock.d/diagnostic-absent-20260906.json','/dev/null','--no-cli-pager']
r=subprocess.run([*base,'--debug'],capture_output=True,text=True)
s=r.stderr
start=s.rfind('Traceback (most recent call last):')
print(s[start:] if start>=0 else 'No traceback')
for options in [['--output','json'],['--output','text']]:
 r=subprocess.run([*base,*options],capture_output=True,text=True)
 print(options,r.returncode,r.stderr[-500:])
PY
