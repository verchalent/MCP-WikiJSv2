# wikijs-skill

Claude Code skill for interacting with a Wiki.js v2 instance. Replaces the
MCP server with a lightweight CLI that Claude invokes directly via the Bash
tool — no daemon, no OAuth, no Docker required.

## How it works

```
Claude Code → Bash tool → wikijs_cli.py → Wiki.js GraphQL API
```

Claude reads `skills/wikijs.md`, maps natural-language requests to CLI
subcommands, runs them via Bash, and formats the JSON output as Markdown.

---

## Prerequisites

- Python 3.11+
- `uv` (recommended) or `pip`
- Wiki.js v2 instance with API access enabled
- Claude Code with skill support

---

## Install

### 1. Clone / copy this folder

```bash
# If working inside the parent repo, it's already at wikijs-skill/
# To use standalone, copy the folder anywhere:
cp -r wikijs-skill/ ~/tools/wikijs-skill
cd ~/tools/wikijs-skill
```

### 2. Install dependencies

```bash
uv pip install -e ".[dev]"
# or
pip install -e ".[dev]"
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
WIKIJS_URL=http://your-wikijs-host:3000
WIKIJS_API_KEY=your-api-key-here
```

Get the API key from **Wiki.js Admin → API Access → Add API Key**. Grant the
key the permissions it needs (read-only for search/list/get; admin for
create/update/delete).

### 4. Install the skill

Copy `skills/wikijs.md` into Claude Code's skill directory for your project:

```bash
# Project-level (recommended — applies only to this repo)
mkdir -p /path/to/your/project/.claude/skills
cp skills/wikijs.md /path/to/your/project/.claude/skills/wikijs.md

# User-level (applies to all projects)
mkdir -p ~/.claude/skills
cp skills/wikijs.md ~/.claude/skills/wikijs.md
```

Then update the skill file's CLI path to match where `wikijs_cli.py` lives
on your machine. Find this line in `skills/wikijs.md`:

```
cd /path/to/project/wikijs-skill
python wikijs_cli.py <subcommand> [args]
```

Replace `/path/to/project/wikijs-skill` with the actual absolute path.

### 5. Verify

```bash
# Smoke test — should print JSON with your pages
cd /path/to/wikijs-skill
python wikijs_cli.py list --limit 5
```

---

## Usage

### Via Claude Code

Once the skill is installed, Claude triggers automatically when you mention
"wiki" in a prompt, or you can invoke it explicitly:

```
/wikijs search docker
/wikijs list pages sorted by date
/wikijs show page 15
/wikijs get the page at guides/installation
/wikijs create a page titled "Deploy Guide" at path deploy/guide
/wikijs update page 15, unpublish it
/wikijs delete page 42
```

### Directly from the command line

```bash
cd /path/to/wikijs-skill

# Search
python wikijs_cli.py search "docker"

# List (with pagination)
python wikijs_cli.py list --limit 20 --offset 0 --order-by UPDATED

# Get by ID
python wikijs_cli.py get 15

# Get by path
python wikijs_cli.py get-path guides/installation --locale en

# Create
python wikijs_cli.py create \
  --title "Deploy Guide" \
  --path "deploy/guide" \
  --content "# Deploy Guide\n\nSteps here." \
  --description "How to deploy" \
  --tags devops linux

# Update (unspecified fields unchanged)
python wikijs_cli.py update 15 --title "New Title"
python wikijs_cli.py update 15 --no-published        # unpublish
python wikijs_cli.py update 15 --tags devops infra   # replace tags

# Delete
python wikijs_cli.py delete 42
```

All commands output JSON to stdout. Errors go to stderr with exit code 1.

---

## CLI reference

| Subcommand | Required args | Key options |
|---|---|---|
| `search` | `query` | — |
| `list` | — | `--limit N`, `--offset N`, `--order-by TITLE\|PATH\|CREATED\|UPDATED` |
| `get` | `page_id` | — |
| `get-path` | `path` | `--locale en` |
| `create` | `--title`, `--path`, `--content` | `--description`, `--editor`, `--draft`, `--private`, `--tags` |
| `update` | `page_id` | `--title`, `--content`, `--description`, `--published/--no-published`, `--private/--no-private`, `--tags` |
| `delete` | `page_id` | — |

---

## Running tests

Tests use `pytest-httpserver` to spin up a local mock GraphQL endpoint and
call the CLI as a subprocess — no live Wiki.js instance needed.

```bash
cd /path/to/wikijs-skill
pytest -v
```

---

## File structure

```
wikijs-skill/
  wikijs_cli.py        # CLI entry point — 7 subcommands
  wikijs_client.py     # Async GraphQL client (httpx)
  wikijs_errors.py     # Error mapping
  skills/
    wikijs.md          # Claude Code skill definition
  tests/
    test_cli.py        # Shell integration tests
  pyproject.toml       # Dependencies (httpx, pydantic, python-dotenv)
  .env.example         # Environment variable template
  README.md            # This file
```

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `WIKIJS_URL` | Yes | Base URL of Wiki.js instance, no trailing slash |
| `WIKIJS_API_KEY` | Yes | API key from Wiki.js Admin → API Access |

Variables are read from `.env` in the skill folder, or from the shell
environment. Shell environment takes precedence over `.env`.
