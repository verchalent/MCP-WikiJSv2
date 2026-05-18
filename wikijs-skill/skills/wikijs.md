# Wiki.js Skill

## When to use

Trigger automatically when the user asks about wiki pages, wiki content, or
anything involving "wiki" in context. Also invoked explicitly via `/wikijs`.

Examples that trigger this skill:
- "search the wiki for docker"
- "show me the wiki page about installation"
- "create a wiki page called..."
- "update wiki page 15 to..."
- "list all wiki pages"
- "delete wiki page 42"
- "/wikijs <anything>"

---

## Setup

Required environment variables (read from `.env` or shell):
- `WIKIJS_URL` — base URL of your Wiki.js instance (e.g. `http://wiki.local`)
- `WIKIJS_API_KEY` — API key from Wiki.js admin → API Access

The CLI lives at `wikijs-skill/wikijs_cli.py` relative to the project root.
Run it from that directory so local imports resolve:

```bash
cd /path/to/project/wikijs-skill
python wikijs_cli.py <subcommand> [args]
```

---

## Operations and CLI mapping

### Search pages
User: "search wiki for X" / "find wiki pages about X"
```bash
python wikijs_cli.py search "X"
```

### List pages
User: "list wiki pages" / "show all pages" / "list pages sorted by date"
```bash
python wikijs_cli.py list [--limit N] [--offset N] [--order-by TITLE|PATH|CREATED|UPDATED]
```

### Get page by ID
User: "show wiki page 15" / "get page id 15"
```bash
python wikijs_cli.py get <page_id>
```

### Get page by path
User: "show wiki page at guides/install" / "get the home page"
```bash
python wikijs_cli.py get-path "guides/install" [--locale en]
```

### Create page
User: "create a wiki page titled X at path Y with content..."
```bash
python wikijs_cli.py create \
  --title "Title" \
  --path "url/path" \
  --content "Markdown body" \
  [--description "Short summary"] \
  [--locale en] \
  [--editor markdown|ckeditor|code|asciidoc] \
  [--draft] \
  [--private] \
  [--tags tag1 tag2]
```

### Update page
User: "update wiki page 15, change the title to X" / "unpublish page 42"
```bash
python wikijs_cli.py update <page_id> \
  [--title "New title"] \
  [--content "New content"] \
  [--description "New desc"] \
  [--published | --no-published] \
  [--private | --no-private] \
  [--tags tag1 tag2]
```
Only specified flags are changed; all others keep their current values.

### Delete page
User: "delete wiki page 42"

**Always confirm with the user before running delete.** State the page ID and
title (fetch with `get` first if title is unknown).

```bash
python wikijs_cli.py delete <page_id>
```

---

## Output handling

All subcommands print JSON to stdout. Format the response as Markdown for the
user — do not dump raw JSON unless the user explicitly asks for it.

**Search results:**
```
Found N page(s) matching "query":

| Title | Path | Locale |
|-------|------|--------|
| ...   | ...  | ...    |
```

**List results:**
```
Showing N of TOTAL pages (sorted by FIELD):

| ID | Title | Path | Updated |
|----|-------|------|---------|
| ...| ...   | ...  | ...     |

[More pages — use offset=X to continue]
```

**Single page (get / get-path):**
```markdown
# Title (id: N)
- **Path**: `path/here`
- **Tags**: tag1, tag2
- **Published**: True | **Private**: False
- **Updated**: 2026-01-01T00:00:00Z

---

<page content here>
```

**Create / update / delete:**
```
✓ Page created successfully. ID: 42, path: guides/install
```
(or surface the error message if `succeeded` is false)

---

## Error handling

- Exit code 1 + JSON on stderr = error. Surface the `"error"` field to the user.
- `WIKIJS_URL not set` → tell user to set the env var.
- `Unauthorized` → tell user to check `WIKIJS_API_KEY` in Wiki.js admin.
- `Page N not found` → confirm the ID/path with the user.
