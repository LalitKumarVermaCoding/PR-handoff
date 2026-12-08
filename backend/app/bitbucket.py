"""Thin async client for the Bitbucket Data Center REST API (v1.0 / latest).

Only read-only GET endpoints are used. See docs/BITBUCKET_API.md for the full list
and what each one returns.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx

from .config import settings
from .url_parser import PrRef


class BitbucketError(Exception):
    def __init__(self, message: str, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


def _q(path: str) -> str:
    """URL-encode each path component but keep the slashes."""
    return "/".join(quote(part, safe="") for part in path.split("/"))


class BitbucketClient:
    def __init__(self, ref: PrRef, token: str | None = None, username: str | None = None, password: str | None = None):
        self.ref = ref
        base = settings.bitbucket_base_url or ref.base_url
        self.base = base.rstrip("/")
        headers = {"Accept": "application/json", "X-Atlassian-Token": "no-check"}
        auth = None
        token = token or settings.bitbucket_token
        username = username or settings.bitbucket_username
        password = password or settings.bitbucket_password
        if token:
            headers["Authorization"] = f"Bearer {token}"
        elif username and password:
            auth = (username, password)
        self._client = httpx.AsyncClient(
            headers=headers,
            auth=auth,
            timeout=settings.request_timeout,
            verify=settings.verify_ssl,
            follow_redirects=True,
        )
        self._sem = asyncio.Semaphore(settings.max_concurrency)
        self.calls: list[dict[str, Any]] = []  # log of endpoints hit (shown in the handoff appendix)

    # ------------------------------------------------------------------ helpers
    @property
    def repo_api(self) -> str:
        return f"{self.base}/rest/api/latest/projects/{quote(self.ref.project_key, safe='~')}/repos/{quote(self.ref.repo_slug, safe='')}"

    @property
    def pr_api(self) -> str:
        return f"{self.repo_api}/pull-requests/{self.ref.pr_id}"

    async def aclose(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.aclose()

    async def _get(self, url: str, params: dict | None = None, *, expect_json: bool = True, optional: bool = False):
        async with self._sem:
            try:
                resp = await self._client.get(url, params=params)
            except httpx.HTTPError as e:
                self.calls.append({"url": url, "status": "error"})
                if optional:
                    return None
                raise BitbucketError(f"Could not reach Bitbucket: {e}", url=url) from e
        self.calls.append({"url": str(resp.request.url).replace(self.base, ""), "status": resp.status_code})
        if resp.status_code >= 400:
            if optional:
                return None
            raise BitbucketError(_explain_status(resp), status=resp.status_code, url=url)
        if not expect_json:
            return resp
        try:
            return resp.json()
        except ValueError as e:
            if optional:
                return None
            raise BitbucketError(
                "Bitbucket returned HTML instead of JSON — usually a login/SSO page. Check the token.",
                status=resp.status_code,
                url=url,
            ) from e

    async def _paged(self, url: str, params: dict | None = None, limit: int = 500, max_items: int = 5000) -> AsyncIterator[dict]:
        start = 0
        seen = 0
        while True:
            page = await self._get(url, {**(params or {}), "start": start, "limit": limit})
            for v in page.get("values", []):
                yield v
                seen += 1
                if seen >= max_items:
                    return
            if page.get("isLastPage", True):
                return
            start = page.get("nextPageStart", start + limit)

    # ------------------------------------------------------------------ endpoints
    async def application_properties(self) -> dict | None:
        return await self._get(f"{self.base}/rest/api/latest/application-properties", optional=True)

    async def pull_request(self) -> dict:
        return await self._get(self.pr_api)

    async def changes(self, max_items: int) -> list[dict]:
        return [c async for c in self._paged(f"{self.pr_api}/changes", {"withComments": "false"}, max_items=max_items)]

    async def file_diff(self, path: str, src_path: str | None, context_lines: int) -> dict | None:
        params: dict[str, Any] = {"contextLines": context_lines, "whitespace": "", "withComments": "false"}
        if src_path:
            params["srcPath"] = src_path
        return await self._get(f"{self.pr_api}/diff/{_q(path)}", params, optional=True)

    async def merge_status(self) -> dict | None:
        return await self._get(f"{self.pr_api}/merge", optional=True)

    async def merge_base(self) -> dict | None:
        # Available on newer Data Center versions; we fall back gracefully when missing.
        return await self._get(f"{self.pr_api}/merge-base", optional=True)

    async def commits(self, max_items: int = 200) -> list[dict]:
        try:
            return [c async for c in self._paged(f"{self.pr_api}/commits", limit=100, max_items=max_items)]
        except BitbucketError:
            return []

    async def activities(self, max_items: int = 200) -> list[dict]:
        try:
            return [a async for a in self._paged(f"{self.pr_api}/activities", limit=100, max_items=max_items)]
        except BitbucketError:
            return []

    async def raw_file(self, path: str, at: str) -> str | None:
        """File content at a commit. Tries REST raw, then UI raw, then the JSON browse API."""
        for url in (
            f"{self.repo_api}/raw/{_q(path)}",
            f"{self.ref.ui_url.rsplit('/pull-requests', 1)[0].replace(self.ref.base_url, self.base)}/raw/{_q(path)}",
        ):
            resp = await self._get(url, {"at": at}, expect_json=False, optional=True)
            if resp is not None and "text/html" not in resp.headers.get("content-type", ""):
                return _decode(resp.content)
        # JSON browse fallback (paged lines)
        lines: list[str] = []
        start = 0
        while True:
            page = await self._get(f"{self.repo_api}/browse/{_q(path)}", {"at": at, "start": start, "limit": 5000}, optional=True)
            if not page or "lines" not in page:
                return None if not lines else "\n".join(lines)
            lines.extend(l.get("text", "") for l in page["lines"])
            if page.get("isLastPage", True):
                return "\n".join(lines) + "\n"
            start = page.get("nextPageStart", start + 5000)


def _decode(data: bytes) -> str | None:
    if b"\x00" in data[:8000]:
        return None  # binary
    for enc in ("utf-8", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _explain_status(resp: httpx.Response) -> str:
    detail = ""
    try:
        errs = resp.json().get("errors") or []
        if errs:
            detail = errs[0].get("message", "")
    except Exception:
        pass
    hints = {
        401: "Not authenticated — set BITBUCKET_TOKEN (HTTP access token) or paste a token in the UI.",
        403: "The token doesn't have READ access to this repository.",
        404: "Pull request or repository not found — check the link, or that the token can see this project.",
    }
    base = hints.get(resp.status_code, f"Bitbucket returned HTTP {resp.status_code}.")
    return f"{base} {detail}".strip()
