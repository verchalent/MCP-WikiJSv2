#!/usr/bin/env python3
"""Wiki.js CLI — calls the GraphQL API and prints JSON to stdout.

Usage:
    python wikijs_cli.py search <query>
    python wikijs_cli.py list [--limit N] [--offset N] [--order-by FIELD]
    python wikijs_cli.py get <page_id>
    python wikijs_cli.py get-path <path> [--locale en]
    python wikijs_cli.py create --title T --path P --content C [options]
    python wikijs_cli.py update <page_id> [--title T] [--content C] ...
    python wikijs_cli.py delete <page_id>

Reads WIKIJS_URL and WIKIJS_API_KEY from environment or .env file.
Output: JSON to stdout. Errors: JSON to stderr, exit code 1.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from wikijs_client import WikiJSClient
from wikijs_errors import handle_api_error

_PAGE_SUMMARY_FIELDS = "id path title description locale createdAt updatedAt"
_PAGE_FULL_FIELDS = (
    "id path title description content locale editor "
    "isPublished isPrivate tags { tag } createdAt updatedAt"
)


def _paginate(items: list, limit: int, offset: int) -> dict:
    total = len(items)
    page_items = items[offset : offset + limit]
    return {
        "total": total,
        "count": len(page_items),
        "offset": offset,
        "items": page_items,
        "has_more": total > offset + len(page_items),
        "next_offset": (offset + len(page_items)) if total > offset + len(page_items) else None,
    }


def _get_client() -> WikiJSClient:
    url = os.environ.get("WIKIJS_URL", "").strip()
    key = os.environ.get("WIKIJS_API_KEY", "").strip()
    if not url:
        _die("WIKIJS_URL not set")
    if not key:
        _die("WIKIJS_API_KEY not set")
    return WikiJSClient(base_url=url, api_key=key)


def _die(msg: str) -> None:
    print(json.dumps({"error": msg}), file=sys.stderr)
    sys.exit(1)


def _err(e: Exception) -> None:
    print(handle_api_error(e), file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

async def cmd_search(args: argparse.Namespace) -> None:
    gql = """
    query SearchPages($query: String!) {
      pages {
        search(query: $query) {
          results { id title path description locale }
          suggestions
          totalHits
        }
      }
    }
    """
    try:
        data = await _get_client().query(gql, {"query": args.query})
        search = data["pages"]["search"]
        print(json.dumps({
            "totalHits": search.get("totalHits", 0),
            "suggestions": search.get("suggestions", []),
            "results": search.get("results", []),
        }, indent=2))
    except Exception as e:
        _err(e)


async def cmd_list(args: argparse.Namespace) -> None:
    order_by = args.order_by.upper()
    gql = f"""
    query ListPages($orderBy: PageOrderBy) {{
      pages {{
        list(orderBy: $orderBy) {{
          {_PAGE_SUMMARY_FIELDS}
        }}
      }}
    }}
    """
    try:
        data = await _get_client().query(gql, {"orderBy": order_by})
        print(json.dumps(_paginate(data["pages"]["list"], args.limit, args.offset), indent=2))
    except Exception as e:
        _err(e)


async def cmd_get(args: argparse.Namespace) -> None:
    gql = f"""
    query GetPage($id: Int!) {{
      pages {{
        single(id: $id) {{
          {_PAGE_FULL_FIELDS}
        }}
      }}
    }}
    """
    try:
        data = await _get_client().query(gql, {"id": args.page_id})
        page = data["pages"]["single"]
        if page is None:
            _die(f"Page {args.page_id} not found")
        page["tags"] = [t["tag"] for t in (page.get("tags") or [])]
        print(json.dumps(page, indent=2))
    except Exception as e:
        _err(e)


async def cmd_get_path(args: argparse.Namespace) -> None:
    gql = f"""
    query GetPageByPath($path: String!, $locale: String!) {{
      pages {{
        singleByPath(path: $path, locale: $locale) {{
          {_PAGE_FULL_FIELDS}
        }}
      }}
    }}
    """
    try:
        data = await _get_client().query(gql, {"path": args.path, "locale": args.locale})
        page = data["pages"]["singleByPath"]
        if page is None:
            _die(f"No page at path '{args.path}' (locale: {args.locale})")
        page["tags"] = [t["tag"] for t in (page.get("tags") or [])]
        print(json.dumps(page, indent=2))
    except Exception as e:
        _err(e)


async def cmd_create(args: argparse.Namespace) -> None:
    gql = """
    mutation CreatePage(
      $title: String! $path: String! $content: String! $description: String!
      $locale: String! $editor: String! $isPublished: Boolean! $isPrivate: Boolean!
      $tags: [String]!
    ) {
      pages {
        create(
          title: $title path: $path content: $content description: $description
          locale: $locale editor: $editor isPublished: $isPublished
          isPrivate: $isPrivate tags: $tags
        ) {
          responseResult { succeeded errorCode message }
          page { id path }
        }
      }
    }
    """
    try:
        data = await _get_client().mutate(gql, {
            "title": args.title,
            "path": args.path.lstrip("/"),
            "content": args.content,
            "description": args.description or "",
            "locale": args.locale,
            "editor": args.editor,
            "isPublished": not args.draft,
            "isPrivate": args.private,
            "tags": args.tags or [],
        })
        payload = data["pages"]["create"]
        page = payload.get("page") or {}
        print(json.dumps({
            "succeeded": True,
            "page_id": page.get("id"),
            "path": page.get("path"),
            "message": payload["responseResult"].get("message") or "Page created successfully.",
        }, indent=2))
    except Exception as e:
        _err(e)


async def cmd_update(args: argparse.Namespace) -> None:
    client = _get_client()
    fetch_gql = f"""
    query GetPage($id: Int!) {{
      pages {{ single(id: $id) {{ {_PAGE_FULL_FIELDS} }} }}
    }}
    """
    try:
        fetch_data = await client.query(fetch_gql, {"id": args.page_id})
        current = fetch_data["pages"]["single"]
        if current is None:
            _die(f"Page {args.page_id} not found")
    except Exception as e:
        _err(e)

    current_tags = [t["tag"] for t in (current.get("tags") or [])]
    gql = """
    mutation UpdatePage(
      $id: Int! $title: String! $content: String! $description: String!
      $editor: String! $isPublished: Boolean! $isPrivate: Boolean! $tags: [String]!
    ) {
      pages {
        update(
          id: $id title: $title content: $content description: $description
          editor: $editor isPublished: $isPublished isPrivate: $isPrivate tags: $tags
        ) {
          responseResult { succeeded errorCode message }
          page { id }
        }
      }
    }
    """
    try:
        data = await client.mutate(gql, {
            "id": args.page_id,
            "title": args.title if args.title is not None else current["title"],
            "content": args.content if args.content is not None else current["content"],
            "description": args.description if args.description is not None else (current.get("description") or ""),
            "editor": current.get("editor", "markdown"),
            "isPublished": args.published if args.published is not None else current.get("isPublished", True),
            "isPrivate": args.private if args.private is not None else current.get("isPrivate", False),
            "tags": args.tags if args.tags is not None else current_tags,
        })
        payload = data["pages"]["update"]
        print(json.dumps({
            "succeeded": True,
            "page_id": args.page_id,
            "message": payload["responseResult"].get("message") or "Page updated successfully.",
        }, indent=2))
    except Exception as e:
        _err(e)


async def cmd_delete(args: argparse.Namespace) -> None:
    gql = """
    mutation DeletePage($id: Int!) {
      pages {
        delete(id: $id) {
          responseResult { succeeded errorCode message }
        }
      }
    }
    """
    try:
        data = await _get_client().mutate(gql, {"id": args.page_id})
        payload = data["pages"]["delete"]
        print(json.dumps({
            "succeeded": True,
            "page_id": args.page_id,
            "message": payload["responseResult"].get("message") or "Page deleted successfully.",
        }, indent=2))
    except Exception as e:
        _err(e)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wikijs_cli.py",
        description="Wiki.js CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("search", help="Full-text search across all pages")
    p.add_argument("query")

    p = sub.add_parser("list", help="List pages with sorting and pagination")
    p.add_argument("--limit", type=int, default=20, metavar="N")
    p.add_argument("--offset", type=int, default=0, metavar="N")
    p.add_argument("--order-by", default="TITLE", dest="order_by",
                   choices=["TITLE", "PATH", "CREATED", "UPDATED"])

    p = sub.add_parser("get", help="Fetch full page by numeric ID")
    p.add_argument("page_id", type=int)

    p = sub.add_parser("get-path", help="Fetch full page by URL path")
    p.add_argument("path")
    p.add_argument("--locale", default="en")

    p = sub.add_parser("create", help="Create a new page")
    p.add_argument("--title", required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--content", required=True)
    p.add_argument("--description", default="")
    p.add_argument("--locale", default="en")
    p.add_argument("--editor", default="markdown",
                   choices=["markdown", "ckeditor", "code", "asciidoc"])
    p.add_argument("--draft", action="store_true", help="Do not publish immediately")
    p.add_argument("--private", action="store_true")
    p.add_argument("--tags", nargs="*", metavar="TAG")

    p = sub.add_parser("update", help="Update an existing page (unspecified fields unchanged)")
    p.add_argument("page_id", type=int)
    p.add_argument("--title")
    p.add_argument("--content")
    p.add_argument("--description")
    p.add_argument("--published", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--private", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--tags", nargs="*", metavar="TAG")

    p = sub.add_parser("delete", help="Permanently delete a page by ID")
    p.add_argument("page_id", type=int)

    return parser


_DISPATCH = {
    "search": cmd_search,
    "list": cmd_list,
    "get": cmd_get,
    "get-path": cmd_get_path,
    "create": cmd_create,
    "update": cmd_update,
    "delete": cmd_delete,
}


def main() -> None:
    args = _build_parser().parse_args()
    asyncio.run(_DISPATCH[args.command](args))


if __name__ == "__main__":
    main()
