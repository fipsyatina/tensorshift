#!/bin/sh
set -eu
psql --username ts_admin --dbname tensorshift -X -v ON_ERROR_STOP=1 <<'SQL'
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
DO $body$
BEGIN
    EXECUTE format('CREATE ROLE ts_owner LOGIN PASSWORD %L', rtrim(pg_read_file('/run/secrets/owner'), E'\n\r'));
    EXECUTE format('CREATE ROLE ts_app LOGIN PASSWORD %L', rtrim(pg_read_file('/run/secrets/app'), E'\n\r'));
    EXECUTE format('CREATE ROLE ts_reader LOGIN PASSWORD %L', rtrim(pg_read_file('/run/secrets/reader'), E'\n\r'));
END $body$;
ALTER DATABASE tensorshift OWNER TO ts_owner;
REVOKE ALL ON DATABASE tensorshift FROM PUBLIC;
GRANT CONNECT ON DATABASE tensorshift TO ts_app, ts_reader;
SQL
