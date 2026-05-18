"""Async GraphQL client for the Wiki.js v2 API."""

from typing import Any, Dict, Optional

import httpx

from wikijs_errors import WikiJSError

_GQL_ENDPOINT = "/graphql"
_TIMEOUT = 30.0


class WikiJSClient:
    """Thin async wrapper around the Wiki.js GraphQL API."""

    def __init__(self, base_url: str, api_key: str) -> None:
        self._url = base_url.rstrip("/") + _GQL_ENDPOINT
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    async def query(self, gql: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return await self._execute(gql, variables)

    async def mutate(self, gql: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = await self._execute(gql, variables)
        for _ns, ns_payload in data.items():
            if isinstance(ns_payload, dict):
                for _op, op_payload in ns_payload.items():
                    if isinstance(op_payload, dict) and "responseResult" in op_payload:
                        result = op_payload["responseResult"]
                        if not result.get("succeeded", False):
                            msg = result.get("message") or f"errorCode={result.get('errorCode')}"
                            raise WikiJSError(msg)
                    break
            break
        return data

    async def _execute(self, gql: str, variables: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"query": gql}
        if variables:
            payload["variables"] = variables

        async with httpx.AsyncClient(headers=self._headers, timeout=_TIMEOUT) as client:
            response = await client.post(self._url, json=payload)
            response.raise_for_status()

        body = response.json()
        if errors := body.get("errors"):
            messages = "; ".join(e.get("message", str(e)) for e in errors)
            raise WikiJSError(messages)

        return body.get("data", {})
