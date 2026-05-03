"""Lightweight GitHub API client for enrichment and mutations."""

from __future__ import annotations

import json
import logging
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .config import GithubConfig

logger = logging.getLogger(__name__)

_API_BASE = "https://api.github.com"
_GRAPHQL_URL = "https://api.github.com/graphql"
_USER_AGENT = "CareerOS-GitHub/0.1"
_ACCEPT = "application/vnd.github+json"
_TIMEOUT = 30
_RATE_LIMIT_FLOOR = 5


class GitHubAPIError(Exception):
    """Raised on non-2xx responses from the GitHub API."""

    def __init__(self, status_code: int, message: str, url: str) -> None:
        self.status_code = status_code
        self.message = message
        self.url = url
        super().__init__(f"GitHub API {status_code}: {message} ({url})")


def _resolve_token(
    explicit: str | None,
    config: GithubConfig | None,
) -> str | None:
    """Resolve a GitHub token through the four-step fallback chain.

    1. Explicit argument
    2. ``config.token_env`` environment variable
    3. ``GITHUB_TOKEN`` environment variable (if not already tried)
    4. ``gh auth token`` subprocess fallback
    """
    import os

    if explicit:
        return explicit

    if config and config.token_env:
        val = os.environ.get(config.token_env)
        if val:
            return val
        # If the custom env name is not GITHUB_TOKEN, also try GITHUB_TOKEN
        if config.token_env != "GITHUB_TOKEN":
            val = os.environ.get("GITHUB_TOKEN")
            if val:
                return val
    else:
        val = os.environ.get("GITHUB_TOKEN")
        if val:
            return val

    # Subprocess fallback: gh CLI
    try:
        result = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return None


def _parse_link_header(header: str) -> dict[str, str]:
    """Parse a Link header into a dict of rel to url."""
    links: dict[str, str] = {}
    for part in header.split(","):
        section = part.strip()
        if ";" not in section:
            continue
        url_part, _, rel_part = section.partition(";")
        url = url_part.strip().strip("<>")
        rel = ""
        for token in rel_part.strip().split(";"):
            token = token.strip()
            if token.startswith('rel="'):
                rel = token[5:].rstrip('"')
        if rel:
            links[rel] = url
    return links


class GitHubClient:
    """Lightweight GitHub API client for enrichment and mutations.

    Designed for ~50-100 API calls per import (language stats, topics,
    pinned repos), NOT for bulk data fetching.
    """

    def __init__(
        self,
        token: str | None = None,
        config: GithubConfig | None = None,
    ) -> None:
        self._token = _resolve_token(token, config)
        self._config = config or GithubConfig()

    @property
    def authenticated(self) -> bool:
        """Whether a token was resolved."""
        return self._token is not None

    def _build_headers(
        self,
        *,
        etag: str | None = None,
        content_type: str | None = None,
    ) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": _ACCEPT,
            "User-Agent": _USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if etag:
            headers["If-None-Match"] = etag
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _build_url(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
    ) -> str:
        url = f"{_API_BASE}{endpoint}" if not endpoint.startswith("http") else endpoint
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        return url

    def _handle_rate_limit(self, resp_headers: Any) -> None:
        """Auto-wait when rate-limit remaining drops below floor."""
        remaining_str = resp_headers.get("X-RateLimit-Remaining", "")
        reset_str = resp_headers.get("X-RateLimit-Reset", "")
        if not remaining_str or not reset_str:
            return

        try:
            remaining = int(remaining_str)
            reset_at = int(reset_str)
        except ValueError:
            return

        if remaining < _RATE_LIMIT_FLOOR:
            wait = max(0, reset_at - int(time.time())) + 1
            logger.warning(
                "Rate limit low (%d remaining), waiting %ds",
                remaining,
                wait,
            )
            time.sleep(wait)

    def _handle_error(self, err: urllib.error.HTTPError, url: str) -> None:
        """Raise a structured GitHubAPIError from an HTTPError."""
        body = ""
        try:
            body = err.read().decode("utf-8", errors="replace")
            data = json.loads(body)
            message = data.get("message", body)
        except (json.JSONDecodeError, OSError):
            message = body or str(err)

        if err.code == 401:
            message = (
                f"{message}. Set GITHUB_TOKEN or install the gh CLI (`gh auth login`)."
            )
        elif err.code == 403 and "rate limit" in message.lower():
            # Try auto-wait on rate limit
            self._handle_rate_limit(err.headers)

        raise GitHubAPIError(err.code, message, url)

    def get(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
        *,
        etag: str | None = None,
    ) -> tuple[dict[str, Any] | list[Any] | None, str | None]:
        """GET with conditional request support.

        Returns ``(data, new_etag)``.  Returns ``(None, etag)`` on
        304 Not Modified.
        """
        url = self._build_url(endpoint, params)
        headers = self._build_headers(etag=etag)
        req = urllib.request.Request(url, headers=headers, method="GET")

        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                self._handle_rate_limit(resp.headers)
                data = json.loads(resp.read().decode())
                new_etag = resp.headers.get("ETag")
                return data, new_etag
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return None, etag
            self._handle_error(exc, url)
            raise  # unreachable, _handle_error always raises

    def get_paginated(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
        *,
        max_pages: int = 5,
    ) -> list[Any]:
        """Follow ``Link: <next>`` headers up to *max_pages*.

        Lower default than a bulk client -- enrichment payloads are small.
        """
        all_items: list[Any] = []
        url = self._build_url(endpoint, params)
        headers = self._build_headers()

        for _ in range(max_pages):
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                    self._handle_rate_limit(resp.headers)
                    page_data = json.loads(resp.read().decode())
                    if isinstance(page_data, list):
                        all_items.extend(page_data)
                    else:
                        all_items.append(page_data)

                    link_header = resp.headers.get("Link", "")
                    if not link_header:
                        break
                    links = _parse_link_header(link_header)
                    next_url = links.get("next")
                    if not next_url:
                        break
                    url = next_url
            except urllib.error.HTTPError as exc:
                self._handle_error(exc, url)

        return all_items

    def put(self, endpoint: str) -> bool:
        """PUT for mutations (star, follow). Returns True on success."""
        url = self._build_url(endpoint)
        headers = self._build_headers(content_type="application/json")
        req = urllib.request.Request(url, headers=headers, method="PUT", data=b"")

        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                self._handle_rate_limit(resp.headers)
                return resp.status in (200, 204)
        except urllib.error.HTTPError as exc:
            self._handle_error(exc, url)
            return False  # unreachable

    def delete(self, endpoint: str) -> bool:
        """DELETE for mutations (unstar, unfollow). Returns True."""
        url = self._build_url(endpoint)
        headers = self._build_headers()
        req = urllib.request.Request(url, headers=headers, method="DELETE")

        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                self._handle_rate_limit(resp.headers)
                return resp.status in (200, 204)
        except urllib.error.HTTPError as exc:
            self._handle_error(exc, url)
            return False  # unreachable

    def graphql(
        self,
        query: str,
        variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST to the GraphQL API.

        Used for pinned repos and pin mutations.  Requires authentication.
        """
        if not self._token:
            raise GitHubAPIError(
                401,
                "GraphQL API requires authentication",
                _GRAPHQL_URL,
            )

        payload: dict[str, Any] = {"query": query}
        if variables:
            payload["variables"] = variables

        headers = self._build_headers(content_type="application/json")
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            _GRAPHQL_URL, headers=headers, method="POST", data=body
        )

        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                self._handle_rate_limit(resp.headers)
                data: dict[str, Any] = json.loads(resp.read().decode())
                if "errors" in data:
                    msg = data["errors"][0].get("message", str(data["errors"]))
                    raise GitHubAPIError(
                        200,
                        f"GraphQL error: {msg}",
                        _GRAPHQL_URL,
                    )
                return data
        except urllib.error.HTTPError as exc:
            self._handle_error(exc, _GRAPHQL_URL)
            raise  # unreachable

    def check_rate_limit(self) -> dict[str, Any]:
        """GET ``/rate_limit`` and return the resource summary."""
        data, _ = self.get("/rate_limit")
        if data is None:
            return {}
        if isinstance(data, dict):
            return data
        return {}
