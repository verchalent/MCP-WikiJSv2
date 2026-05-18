# Migration Plan: MCP Server → Claude Code Skill

## Goal

Replace the FastMCP server + OAuth 2.1 infrastructure with a Claude Code skill
(`.md` definition) that invokes a thin CLI wrapper to call the Wiki.js GraphQL
API directly via Bash. No daemon, no MCP protocol, no OAuth dance.

### Success criterion

`/wikijs search docker` in Claude Code invokes the skill, which runs
`python wikijs_cli.py search "docker"` and returns results — using only
`WIKIJS_URL` and `WIKIJS_API_KEY` from the environment.

---

## Current vs Target Architecture

```
CURRENT                              TARGET
───────────────────────────────      ────────────────────────────────
Claude Code → MCP protocol           Claude Code → Bash tool
  → uvicorn/FastMCP server             → wikijs_cli.py <command>
    → OAuth 2.1 flow                     → client.py (unchanged)
      → BearerAuthMiddleware               → Wiki.js GraphQL API
        → WikiJSClient
          → Wiki.js GraphQL API
```

---

## What to Remove

| File / Dependency | Reason |
|---|---|
| `src/wikijs_mcp/server.py` | Entire MCP/OAuth/uvicorn layer gone |
| `src/wikijs_mcp/tools/` dir | Logic moved into CLI + skill |
| `mcp[cli]>=1.0.0` dep | No longer needed |
| `starlette>=0.40.0` dep | No longer needed |
| `uvicorn>=0.30.0` dep | No longer needed |
| `Dockerfile` / `docker-compose.yml` | No server to containerise |
| `.mcp.json` | No MCP server to register |

---

## What to Keep (unchanged)

| File | Notes |
|---|---|
| `src/wikijs_mcp/client.py` | `WikiJSClient` works standalone |
| `src/wikijs_mcp/errors.py` | `_handle_api_error` unchanged |
| `src/wikijs_mcp/models.py` | Pydantic models kept as-is |
| `.env` / `.env.example` | `WIKIJS_URL` + `WIKIJS_API_KEY` still needed |
| `tests/` | Update imports; logic tests unchanged |

---

## New Artifacts

### 1. `wikijs_cli.py` (project root)

Thin CLI entry point the skill invokes via Bash.
Uses `argparse` subcommands mirroring the 7 existing tools.
Calls `WikiJSClient` directly; prints JSON to stdout.

Subcommands:
```
wikijs_cli.py search   <query>
wikijs_cli.py list     [--limit N] [--offset N] [--order-by FIELD]
wikijs_cli.py get      <page_id>
wikijs_cli.py get-path <path> [--locale en]
wikijs_cli.py create   --title T --path P --content C [options]
wikijs_cli.py update   <page_id> [--title T] [--content C] ...
wikijs_cli.py delete   <page_id>
```

Reads `WIKIJS_URL` + `WIKIJS_API_KEY` from env (or `.env` via dotenv).
Exits non-zero on error; prints JSON error object.

### 2. `.claude/skills/wikijs.md`

Claude Code skill definition. Invoked with `/wikijs <natural-language request>`.

Content:
- When/how to invoke the skill (trigger phrases)
- Map user intent → CLI subcommand
- Run `python wikijs_cli.py <subcommand> <args>` via Bash tool
- Parse JSON output; format response as Markdown
- Error handling: surface CLI stderr/exit codes as error messages

### 3. Updated `pyproject.toml`

Remove: `mcp[cli]`, `starlette`, `uvicorn`
Keep: `httpx`, `pydantic`, `python-dotenv`
Add: nothing new

---

## Migration Steps

### Phase 1 — Extract tool logic into CLI (est. 2–3 hrs)

1. Create `wikijs_cli.py` with `asyncio.run(main())` entry point
2. Port each tool from `tools/pages.py` → CLI subcommand function
   - `search` → `wikijs_search_pages` logic
   - `list` → `wikijs_list_pages` logic
   - `get` → `wikijs_get_page` logic
   - `get-path` → `wikijs_get_page_by_path` logic
   - `create` → `wikijs_create_page` logic
   - `update` → `wikijs_update_page` logic (fetch-then-patch stays)
   - `delete` → `wikijs_delete_page` logic
3. All output: `json.dumps(..., indent=2)` to stdout
4. Verify: `python wikijs_cli.py search test` returns JSON

### Phase 2 — Write skill definition (est. 1 hr)

5. Create `.claude/skills/wikijs.md`
6. Define trigger: `/wikijs` or invoked automatically when user asks about wiki
7. Map natural-language intents to CLI args
8. Document env var requirements (`WIKIJS_URL`, `WIKIJS_API_KEY`)
9. Define output formatting (Markdown tables for lists, code blocks for content)

### Phase 3 — Clean up (est. 30 min)

10. Delete `src/wikijs_mcp/server.py`
11. Delete `src/wikijs_mcp/tools/` directory
12. Delete `Dockerfile`, `docker-compose.yml`
13. Remove server deps from `pyproject.toml`
14. Update `tests/` — remove tool registration tests; add CLI integration tests
15. Run `python -m py_compile wikijs_cli.py` + existing model/error tests

### Phase 4 — Validation (est. 30 min)

16. Manual: `/wikijs list pages` → expect paginated JSON
17. Manual: `/wikijs search "docker"` → expect search results
18. Manual: `/wikijs get page 1` → expect full page content
19. Confirm no `mcp`/`starlette`/`uvicorn` imports remain

---

## Risk / Trade-offs

| Item | Risk | Mitigation |
|---|---|---|
| Async CLI | `asyncio.run()` adds minor overhead per call | Acceptable — calls are infrequent |
| No MCP protocol | Loses standard MCP tool discovery | Skill file documents all ops explicitly |
| OAuth removed | Remote clients can't use MCP protocol | Not needed — skill runs locally |
| Docker removed | No containerised deployment path | Add back later if remote use needed |
| Fetch-then-patch in `update` | Two GraphQL round trips | Same as current; acceptable |

---

## File Tree After Migration

```
MCP-WikiJSv2/
  wikijs_cli.py              ← NEW: thin CLI entry point
  .claude/
    skills/
      wikijs.md              ← NEW: skill definition
    settings.local.json      ← keep
  src/wikijs_mcp/
    __init__.py              ← keep
    client.py                ← keep (unchanged)
    errors.py                ← keep (unchanged)
    models.py                ← keep (unchanged)
    # server.py              ← DELETED
    # tools/                 ← DELETED
  tests/
    test_client.py           ← keep
    test_errors.py           ← keep
    test_models.py           ← keep
    # test_pages.py          ← DELETED (or repurposed)
    test_cli.py              ← NEW: CLI integration tests
  pyproject.toml             ← updated deps
  .env / .env.example        ← keep
  README.md                  ← update to reflect new usage
```

---

## Decisions (resolved 2026-05-18)

1. **Skill trigger**: both `/wikijs` explicit invocation AND auto-trigger on "wiki" mention
2. **Output format**: CLI always outputs JSON; skill formats as Markdown for Claude consumption
3. **Test strategy**: shell integration tests via `pytest` + `pytest-httpserver` (subprocess calls against local mock HTTP server)
4. **Docker**: deleted — local scripts/env only
