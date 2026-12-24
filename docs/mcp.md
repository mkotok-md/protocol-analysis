# MCP servers for Claude Code

The repo's `.mcp.json` defines three servers. Claude Code asks you once to approve them the first time you start it in this folder. Secrets never go in the file: it reads them from your shell environment. Export them before you start Claude Code; a server whose variable is missing just fails to connect, and the others still work.

| Server | What it's for | Needs |
| --- | --- | --- |
| `github` | Issues, PRs and code search on GitHub | `GITHUB_PAT` |
| `atlassian` | Jira (`PTCL` tickets) and Confluence | Sign-in through `/mcp` |
| `postgres` | Read-only queries on the local database | `MCP_DATABASE_URI`, Docker |

## 1. GitHub

1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) for this repository, with read and write access to Contents, Issues and Pull requests.
2. Export it before you start Claude Code, for example in `~/.zshrc`:
   ```bash
   export GITHUB_PAT="github_pat_..."
   ```

## 2. Atlassian (Jira and Confluence)

Nothing to export. Start Claude Code, run `/mcp`, choose `atlassian` and sign in to your Atlassian Cloud site in the browser. The token is stored by Claude Code, not in the repo.

## 3. PostgreSQL (read-only)

The server runs in Docker (`crystaldba/postgres-mcp`, restricted mode) and connects as the `mcp_readonly` role. Writes are blocked twice over: the MCP server only runs read-only queries, and the role only has `SELECT` on the `public` schema. Its sessions also default to read-only.

1. Start the stack: `docker compose up -d`
2. Create the role, choosing your own password:
   ```bash
   MCP_DB_PASSWORD='choose-a-password' scripts/create-readonly-role.sh
   ```
   Running it again updates the password. Run it after resetting the Postgres volume too.
3. Export the connection string. The MCP server runs in its own container, so it reaches the database through `host.docker.internal` on host port 5433:
   ```bash
   export MCP_DATABASE_URI="postgresql://mcp_readonly:choose-a-password@host.docker.internal:5433/protocol_analysis"
   ```

There's no seed data yet. It comes with the first protocol tables (PTCL-3).

## Check it

Start Claude Code in the repo and run `/mcp`. All three servers should show as connected. Then try:

- "List my open PRs in this repo" (github)
- "Show the acceptance criteria of PTCL-1" (atlassian)
- "Which tables are in the database?" (postgres)
