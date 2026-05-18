"""Shell integration tests for wikijs_cli.py.

Uses pytest-httpserver to spin up a local mock GraphQL endpoint.
Each test calls wikijs_cli.py as a subprocess with WIKIJS_URL pointed
at the mock server, then asserts stdout JSON and exit code.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_httpserver import HTTPServer

CLI = str(Path(__file__).parent.parent / "wikijs_cli.py")
SKILL_DIR = str(Path(__file__).parent.parent)


def run(*args, server: HTTPServer, extra_env: dict | None = None) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "WIKIJS_URL": server.url_for(""),
        "WIKIJS_API_KEY": "test-key",
        **(extra_env or {}),
    }
    return subprocess.run(
        [sys.executable, CLI, *args],
        capture_output=True,
        text=True,
        cwd=SKILL_DIR,
        env=env,
    )


def gql_ok(data: dict) -> dict:
    return {"data": data}


# ---------------------------------------------------------------------------
# Missing env vars
# ---------------------------------------------------------------------------

def test_missing_url_exits_1():
    env = {k: v for k, v in os.environ.items() if k != "WIKIJS_URL"}
    env.pop("WIKIJS_API_KEY", None)
    result = subprocess.run(
        [sys.executable, CLI, "list"],
        capture_output=True, text=True,
        cwd=SKILL_DIR, env=env,
    )
    assert result.returncode == 1
    err = json.loads(result.stderr)
    assert "WIKIJS_URL" in err["error"]


def test_missing_api_key_exits_1(httpserver: HTTPServer):
    env = {
        **os.environ,
        "WIKIJS_URL": httpserver.url_for(""),
    }
    env.pop("WIKIJS_API_KEY", None)
    result = subprocess.run(
        [sys.executable, CLI, "list"],
        capture_output=True, text=True,
        cwd=SKILL_DIR, env=env,
    )
    assert result.returncode == 1
    err = json.loads(result.stderr)
    assert "WIKIJS_API_KEY" in err["error"]


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------

def test_search_returns_results(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "search": {
                "results": [{"id": 1, "title": "Docker Guide", "path": "docker", "description": "", "locale": "en"}],
                "suggestions": [],
                "totalHits": 1,
            }
        }
    }))
    result = run("search", "docker", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["totalHits"] == 1
    assert data["results"][0]["title"] == "Docker Guide"


def test_search_empty_results(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "search": {"results": [], "suggestions": ["docs"], "totalHits": 0}
        }
    }))
    result = run("search", "zzznomatch", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["totalHits"] == 0
    assert data["results"] == []


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------

def test_list_default_pagination(httpserver: HTTPServer):
    pages = [{"id": i, "path": f"page-{i}", "title": f"Page {i}",
               "description": "", "locale": "en", "createdAt": "", "updatedAt": ""}
             for i in range(1, 6)]
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {"list": pages}
    }))
    result = run("list", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["total"] == 5
    assert data["count"] == 5
    assert data["has_more"] is False


def test_list_pagination_has_more(httpserver: HTTPServer):
    pages = [{"id": i, "path": f"p{i}", "title": f"P{i}",
               "description": "", "locale": "en", "createdAt": "", "updatedAt": ""}
             for i in range(1, 31)]
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {"list": pages}
    }))
    result = run("list", "--limit", "10", "--offset", "0", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["count"] == 10
    assert data["has_more"] is True
    assert data["next_offset"] == 10


# ---------------------------------------------------------------------------
# get
# ---------------------------------------------------------------------------

def test_get_page_by_id(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "single": {
                "id": 15, "path": "guides/install", "title": "Install Guide",
                "description": "How to install", "content": "# Install\n\nSteps...",
                "locale": "en", "editor": "markdown", "isPublished": True,
                "isPrivate": False, "tags": [{"tag": "devops"}],
                "createdAt": "2026-01-01T00:00:00Z", "updatedAt": "2026-01-02T00:00:00Z",
            }
        }
    }))
    result = run("get", "15", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["id"] == 15
    assert data["tags"] == ["devops"]


def test_get_page_not_found(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {"single": None}
    }))
    result = run("get", "999", server=httpserver)
    assert result.returncode == 1
    err = json.loads(result.stderr)
    assert "999" in err["error"]


# ---------------------------------------------------------------------------
# get-path
# ---------------------------------------------------------------------------

def test_get_path(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "singleByPath": {
                "id": 3, "path": "home", "title": "Home", "description": "",
                "content": "Welcome", "locale": "en", "editor": "markdown",
                "isPublished": True, "isPrivate": False, "tags": [],
                "createdAt": "", "updatedAt": "",
            }
        }
    }))
    result = run("get-path", "home", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["path"] == "home"
    assert data["tags"] == []


def test_get_path_not_found(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {"singleByPath": None}
    }))
    result = run("get-path", "no/such/page", server=httpserver)
    assert result.returncode == 1
    err = json.loads(result.stderr)
    assert "no/such/page" in err["error"]


# ---------------------------------------------------------------------------
# create
# ---------------------------------------------------------------------------

def test_create_page(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "create": {
                "responseResult": {"succeeded": True, "errorCode": None, "message": ""},
                "page": {"id": 42, "path": "guides/new-page"},
            }
        }
    }))
    result = run(
        "create",
        "--title", "New Page",
        "--path", "guides/new-page",
        "--content", "# New Page\n\nContent here.",
        server=httpserver,
    )
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["succeeded"] is True
    assert data["page_id"] == 42
    assert data["path"] == "guides/new-page"


def test_create_page_strips_leading_slash(httpserver: HTTPServer):
    captured = {}

    def handler(request):
        captured["body"] = request.get_json()
        from werkzeug.wrappers import Response
        return Response(
            json.dumps(gql_ok({
                "pages": {
                    "create": {
                        "responseResult": {"succeeded": True, "errorCode": None, "message": ""},
                        "page": {"id": 1, "path": "no-slash"},
                    }
                }
            })),
            content_type="application/json",
        )

    httpserver.expect_request("/graphql", method="POST").respond_with_handler(handler)
    result = run(
        "create",
        "--title", "T", "--path", "/no-slash", "--content", "C",
        server=httpserver,
    )
    assert result.returncode == 0
    variables = captured["body"]["variables"]
    assert not variables["path"].startswith("/")


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------

def _mock_fetch_then_update(httpserver: HTTPServer, current_page: dict) -> None:
    """Mock server returns current page on first call, update success on second."""
    call_count = {"n": 0}

    def handler(request):
        from werkzeug.wrappers import Response
        call_count["n"] += 1
        if call_count["n"] == 1:
            payload = gql_ok({"pages": {"single": current_page}})
        else:
            payload = gql_ok({
                "pages": {
                    "update": {
                        "responseResult": {"succeeded": True, "errorCode": None, "message": ""},
                        "page": {"id": current_page["id"]},
                    }
                }
            })
        return Response(json.dumps(payload), content_type="application/json")

    httpserver.expect_request("/graphql", method="POST").respond_with_handler(handler)


def test_update_title_only(httpserver: HTTPServer):
    current = {
        "id": 15, "path": "guides/install", "title": "Old Title",
        "description": "desc", "content": "body", "locale": "en",
        "editor": "markdown", "isPublished": True, "isPrivate": False,
        "tags": [], "createdAt": "", "updatedAt": "",
    }
    _mock_fetch_then_update(httpserver, current)
    result = run("update", "15", "--title", "New Title", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["succeeded"] is True
    assert data["page_id"] == 15


def test_update_page_not_found(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {"single": None}
    }))
    result = run("update", "999", "--title", "X", server=httpserver)
    assert result.returncode == 1
    err = json.loads(result.stderr)
    assert "999" in err["error"]


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------

def test_delete_page(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_json(gql_ok({
        "pages": {
            "delete": {
                "responseResult": {"succeeded": True, "errorCode": None, "message": ""}
            }
        }
    }))
    result = run("delete", "42", server=httpserver)
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["succeeded"] is True
    assert data["page_id"] == 42


# ---------------------------------------------------------------------------
# HTTP error handling
# ---------------------------------------------------------------------------

def test_http_401_surfaces_error(httpserver: HTTPServer):
    httpserver.expect_request("/graphql", method="POST").respond_with_data(
        "Unauthorized", status=401, content_type="text/plain"
    )
    result = run("list", server=httpserver)
    assert result.returncode == 1
    assert "Unauthorized" in result.stderr
