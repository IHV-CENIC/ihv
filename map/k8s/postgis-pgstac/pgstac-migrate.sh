#!/bin/sh
# Install the pinned pypgstac, wait for the database, and run the pgSTAC migration. The
# migration Job in postgis-pgstac.yaml runs this file.
set -eu
python -m pip install --timeout 30 --retries 0 --no-cache-dir "pypgstac[psycopg]==0.10.0"
timeout 180 pypgstac pgready
timeout 300 python /migration/migrate.py
pypgstac version
