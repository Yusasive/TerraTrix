-- Runs once when the local Postgres volume is first created.
-- Mirrors the role layout in ARCHITECTURE §11.1. Passwords are local-only.

CREATE ROLE tt_app LOGIN PASSWORD 'tt_app';
CREATE ROLE tt_publisher LOGIN PASSWORD 'tt_publisher';

-- Test database used by the API test suite.
CREATE DATABASE terratrix_test OWNER terratrix;

\connect terratrix
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
GRANT CONNECT ON DATABASE terratrix TO tt_app, tt_publisher;

\connect terratrix_test
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
GRANT CONNECT ON DATABASE terratrix_test TO tt_app, tt_publisher;
