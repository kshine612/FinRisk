-- Runs once, on first start of an empty data volume.
-- Tests use this database so they never touch development data.
SELECT 'CREATE DATABASE finrisk_test OWNER ' || quote_ident(current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'finrisk_test')\gexec
