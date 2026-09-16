#!/usr/bin/env bash
# Refresh the current notebook and repair its checkpoint directory.
set -euo pipefail
PYTHONPATH=/opt/ihv python -m sensors.influxdb.sensor_notebook_home
exec start-singleuser.py "$@"
