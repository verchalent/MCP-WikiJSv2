"""Error types and handling for the Wiki.js CLI."""

import httpx


class WikiJSError(Exception):
    """Raised when the Wiki.js GraphQL API returns an application-level error."""


def handle_api_error(e: Exception) -> str:
    if isinstance(e, WikiJSError):
        return f"Error: Wiki.js API error — {e}"
    if isinstance(e, httpx.HTTPStatusError):
        status = e.response.status_code
        if status == 401:
            return "Error: Unauthorized. Check WIKIJS_API_KEY is valid."
        if status == 403:
            return "Error: Forbidden. API key lacks permission for this operation."
        if status == 404:
            return "Error: Resource not found. Verify the page ID or path."
        if status == 429:
            return "Error: Rate limit exceeded. Wait before retrying."
        return f"Error: Wiki.js returned HTTP {status}."
    if isinstance(e, httpx.TimeoutException):
        return "Error: Request timed out. Check WIKIJS_URL is reachable."
    if isinstance(e, httpx.ConnectError):
        return "Error: Could not connect to Wiki.js. Check WIKIJS_URL."
    return f"Error: Unexpected error — {type(e).__name__}: {e}"
