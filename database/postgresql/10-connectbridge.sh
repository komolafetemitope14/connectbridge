#!/usr/bin/env bash
set -euo pipefail

# Runs only when the dedicated PostgreSQL data directory is initialized.
psql -X --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<'SQL'
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE template1 FROM PUBLIC;
SQL

for service in crm inventory billing middleware; do
    service_upper=${service^^}
    app_key=CB_${service_upper}_APP_PASSWORD
    migrate_key=CB_${service_upper}_MIGRATION_PASSWORD
    export CB_INIT_APP_PASSWORD=${!app_key:?}
    export CB_INIT_MIGRATION_PASSWORD=${!migrate_key:?}
    psql -X --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
        --set database="cb_$service" --set app="cb_${service}_app" --set migrate="cb_${service}_migration" <<'SQL'
\getenv app_password CB_INIT_APP_PASSWORD
\getenv migration_password CB_INIT_MIGRATION_PASSWORD
CREATE ROLE :"app" LOGIN PASSWORD :'app_password';
CREATE ROLE :"migrate" LOGIN PASSWORD :'migration_password';
CREATE DATABASE :"database" OWNER :"migrate";
REVOKE ALL ON DATABASE :"database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"database" TO :"app";
\connect :database
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO :"app";
SQL
done
unset CB_INIT_APP_PASSWORD CB_INIT_MIGRATION_PASSWORD
