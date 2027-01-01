#!/bin/sh
# Create or update the read-only QGIS and pgSTAC login roles and their grants, then check
# each role. The Job in job.yaml runs this file.
set -eu
psql -X -v ON_ERROR_STOP=1 \
  -v qgis_user="${QGIS_READONLY_USER}" \
  -v qgis_password="${QGIS_READONLY_PASSWORD}" \
  -v pgstac_user="${PGSTAC_READONLY_USER}" \
  -v pgstac_password="${PGSTAC_READONLY_PASSWORD}" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'qgis_user')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'qgis_user') \gexec
SELECT format(
  'ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
  :'qgis_user', :'qgis_password'
) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'qgis_user') \gexec
SELECT format('GRANT USAGE ON SCHEMA gis TO %I', :'qgis_user') \gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA gis TO %I', :'qgis_user') \gexec
SELECT format('GRANT SELECT ON ALL SEQUENCES IN SCHEMA gis TO %I', :'qgis_user') \gexec
SELECT format(
  'ALTER DEFAULT PRIVILEGES IN SCHEMA gis GRANT SELECT ON TABLES TO %I',
  :'qgis_user'
) \gexec
SELECT format('REVOKE CREATE ON SCHEMA public, gis FROM %I', :'qgis_user') \gexec
SELECT format('ALTER ROLE %I SET search_path TO gis, public', :'qgis_user') \gexec
SELECT format('ALTER ROLE %I SET default_transaction_read_only TO true', :'qgis_user') \gexec

SELECT format('CREATE ROLE %I LOGIN', :'pgstac_user')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'pgstac_user') \gexec
SELECT format(
  'ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
  :'pgstac_user', :'pgstac_password'
) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'pgstac_user') \gexec
SELECT format('GRANT pgstac_read TO %I', :'pgstac_user') \gexec
SELECT format('REVOKE CREATE ON SCHEMA public FROM %I', :'pgstac_user') \gexec
SELECT format('ALTER ROLE %I SET search_path TO pgstac, public', :'pgstac_user') \gexec
SQL

PGUSER="${QGIS_READONLY_USER}" PGPASSWORD="${QGIS_READONLY_PASSWORD}" \
  psql -X -v ON_ERROR_STOP=1 -At <<'SQL'
SELECT 'qgis_role=' || current_user;
SELECT 'qgis_transaction_read_only=' || current_setting('transaction_read_only');
SELECT 'qgis_gis_select=' || has_table_privilege(
  current_user, 'gis.map_catalog_datasets', 'SELECT'
);
SELECT 'qgis_gis_insert=' || has_table_privilege(
  current_user, 'gis.map_catalog_datasets', 'INSERT'
);
SQL

PGUSER="${PGSTAC_READONLY_USER}" PGPASSWORD="${PGSTAC_READONLY_PASSWORD}" \
  psql -X -v ON_ERROR_STOP=1 -At <<'SQL'
SELECT 'pgstac_role=' || current_user;
SELECT 'pgstac_read_member=' || pg_has_role(current_user, 'pgstac_read', 'member');
SELECT 'pgstac_collections_select=' || has_table_privilege(
  current_user, 'pgstac.collections', 'SELECT'
);
SELECT 'pgstac_collections_insert=' || has_table_privilege(
  current_user, 'pgstac.collections', 'INSERT'
);
SQL
