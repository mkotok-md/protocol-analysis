#!/usr/bin/env bash
# Create (or update) the read-only Postgres role that the postgres MCP server uses.
# Run from anywhere in the repo while `docker compose up` is running:
#
#   MCP_DB_PASSWORD='choose-a-password' scripts/create-readonly-role.sh
#
# Then export the connection string for Claude Code (see docs/mcp.md). The MCP
# server runs in its own container, so it reaches Postgres via host.docker.internal:
#   export MCP_DATABASE_URI="postgresql://mcp_readonly:<password>@host.docker.internal:5433/protocol_analysis"
#
# The role can connect and SELECT from tables in the public schema, including
# tables that migrations create later, and nothing else.
set -euo pipefail

: "${MCP_DB_PASSWORD:?Set MCP_DB_PASSWORD to the password for the read-only role}"
export MCP_DB_PASSWORD MCP_DB_ROLE="${MCP_DB_ROLE:-mcp_readonly}"

cd "$(dirname "$0")/.."

# The password and role go in as env vars (not argv), so they don't show up in `ps`.
# The database and its owner come from the container's own POSTGRES_* settings.
docker compose exec -T -e MCP_DB_PASSWORD -e MCP_DB_ROLE postgres sh -c \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v owner="$POSTGRES_USER" -v db="$POSTGRES_DB"' <<'SQL'
\getenv pw MCP_DB_PASSWORD
\getenv role MCP_DB_ROLE

SELECT format('CREATE ROLE %I LOGIN', :'role')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role')
\gexec

SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'role', :'pw')
\gexec
SELECT format('ALTER ROLE %I SET default_transaction_read_only = on', :'role')
\gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'role')
\gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'role')
\gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA public TO %I', :'role')
\gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT ON TABLES TO %I', :'owner', :'role')
\gexec

\echo Read-only role :role is ready on database :db.
SQL
