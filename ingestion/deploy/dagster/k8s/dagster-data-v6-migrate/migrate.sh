#!/bin/sh
# Copy the Dagster data of the v5 claim to the v6 claim once, without the stale and
# regenerable folders. The Job in job.yaml runs this file.
set -e
mkdir -p /destination/map-ingestion
test ! -e /destination/map-ingestion/.migration-from-v5-complete
cd /source
tar --xattrs --acls --numeric-owner \
  --exclude=./dagster-storage \
  --exclude=./dagster-storage/** \
  --exclude=./reports/unsorted-media-intake-set-parts \
  --exclude=./reports/unsorted-media-intake-set-parts/** \
  --exclude=./reports/sorted-media-metadata-set-parts \
  --exclude=./reports/sorted-media-metadata-set-parts/** \
  --exclude=./cache \
  --exclude=./cache/** \
  -cpf - . | (
  cd /destination/map-ingestion
  tar --xattrs --acls --numeric-owner -xpf -
)
mkdir -p /destination/map-ingestion/dagster-storage
touch /destination/map-ingestion/.migration-from-v5-complete
