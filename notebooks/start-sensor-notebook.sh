#!/usr/bin/env bash
# Seed the public export notebook in the user's persistent home without replacing edits.
set -euo pipefail
python - <<'PY'
from pathlib import Path
import shutil
source = Path('/opt/ihv/dashboard/sensor-notebooks/influx-sensor-export.ipynb')
destination = Path.home() / 'sensor-data-export.ipynb'
try:
    output = destination.open('xb')
except FileExistsError:
    pass
else:
    with source.open('rb') as input_file, output:
        shutil.copyfileobj(input_file, output)
PY
exec start-singleuser.py "$@"
