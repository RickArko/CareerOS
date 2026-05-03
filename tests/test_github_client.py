"""Tests for the lightweight GitHub API client."""

from __future__ import annotations

import http.client
import io
import json
import urllib.error
import urllib.request
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from careeros.career.github.client import (
    GitHubAPIError,
    GitHubClient,
    _parse_link_header,
    _resolve_token,
)
from careeros.career.github.config import GithubConfig

# ── Helpers ──────────────────────────────────────────────────────────────────


def _mock_response(
    body: Any = None,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> MagicMock:
    """Build a mock urllib response object."""
    resp = MagicMock()
    resp.status = status
    encoded = json.dumps(body or {}).encode()
    resp.read.return_value = encoded
    resp.__enter__ = lambda s: s
    resp.__exit__ = MagicMock(return_value=False)

    hdr = http.client.HTTPMessage()
    for key, val in (headers or {}).items():
        hdr[key] = val
    resp.headers = hdr
    return resp


def _http_error(
    status: int,
    body: str = "",
    headers: dict[str, str] | None = None,
) -> urllib.error.HTTPError:
    """Build a mock HTTPError."""
    hdr = http.client.HTTPMessage()
    for key, val in (headers or {}).items():
        hdr[key] = val
    return urllib.error.HTTPError(
        url="https://api.github.com/test",
        code=status,
        msg=http.client.responses.get(status, "Error"),
        hdrs=hdr,
        fp=io.BytesIO(body.encode()),
    )


# ── Token Resolution ────────────────────────────────────────────────────────


class TestTokenResolution:
    def test_explicit_token_wins(self) -> None:
        token = _resolve_token("my-token", GithubConfig())
        assert token == "my-token"

    def test_config_env_var(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MY_GH_TOKEN", "from-custom-env")
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        config = GithubConfig(token_env="MY_GH_TOKEN")
        token = _resolve_token(None, config)
        assert token == "from-custom-env"

    def test_github_token_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GITHUB_TOKEN", "from-default-env")
        config = GithubConfig(token_env="MISSING_VAR")
        token = _resolve_token(None, config)
        assert token == "from-default-env"

    def test_github_token_env_no_config(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GITHUB_TOKEN", "env-token")
        token = _resolve_token(None, None)
        assert token == "env-token"

    @patch("subprocess.run")
    def test_gh_cli_fallback(
        self,
        mock_run: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        mock_run.return_value = MagicMock(returncode=0, stdout="gh-cli-token\n")
        token = _resolve_token(None, GithubConfig(token_env=""))
        assert token == "gh-cli-token"

    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_no_token_returns_none(
        self,
        _mock_run: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        token = _resolve_token(None, GithubConfig(token_env=""))
        assert token is None

    def test_client_authenticated_property(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GITHUB_TOKEN", "test-token")
        client = GitHubClient()
        assert client.authenticated is True

    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_client_unauthenticated(
        self,
        _mock_run: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        client = GitHubClient(config=GithubConfig(token_env=""))
        assert client.authenticated is False


# ── GET ──────────────────────────────────────────────────────────────────────


class TestGet:
    @patch("urllib.request.urlopen")
    def test_sends_correct_headers(
        self,
        mock_urlopen: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("GITHUB_TOKEN", "test-token")
        mock_urlopen.return_value = _mock_response({"login": "rick"})
        client = GitHubClient()

        data, _etag = client.get("/user")

        req = mock_urlopen.call_args[0][0]
        assert req.get_header("Authorization") == "Bearer test-token"
        assert req.get_header("Accept") == "application/vnd.github+json"
        assert req.get_header("User-agent") == "CareerOS-GitHub/0.1"
        assert data == {"login": "rick"}

    @patch("urllib.request.urlopen")
    def test_returns_etag(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(
            {"id": 1}, headers={"ETag": '"abc123"'}
        )
        client = GitHubClient(token="t")

        data, etag = client.get("/repos/test")
        assert data == {"id": 1}
        assert etag == '"abc123"'

    @patch("urllib.request.urlopen")
    def test_sends_if_none_match(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"id": 1})
        client = GitHubClient(token="t")

        client.get("/repos/test", etag='"old-etag"')

        req = mock_urlopen.call_args[0][0]
        assert req.get_header("If-none-match") == '"old-etag"'

    @patch("urllib.request.urlopen")
    def test_304_returns_none_data(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = _http_error(304)
        client = GitHubClient(token="t")

        data, etag = client.get("/repos/test", etag='"cached"')
        assert data is None
        assert etag == '"cached"'

    @patch("urllib.request.urlopen")
    def test_params_appended(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response([])
        client = GitHubClient(token="t")

        client.get("/repos", params={"per_page": "10"})

        req = mock_urlopen.call_args[0][0]
        assert "per_page=10" in req.full_url

    @patch("urllib.request.urlopen")
    def test_no_auth_header_without_token(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"public": True})
        client = GitHubClient.__new__(GitHubClient)
        client._token = None
        client._config = GithubConfig()

        client.get("/repos/public")

        req = mock_urlopen.call_args[0][0]
        assert req.get_header("Authorization") is None

    @patch("urllib.request.urlopen")
    def test_404_raises_github_api_error(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = _http_error(
            404, json.dumps({"message": "Not Found"})
        )
        client = GitHubClient(token="t")

        with pytest.raises(GitHubAPIError) as exc_info:
            client.get("/repos/missing")
        assert exc_info.value.status_code == 404
        assert "Not Found" in exc_info.value.message

    @patch("urllib.request.urlopen")
    def test_401_includes_setup_hint(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = _http_error(
            401, json.dumps({"message": "Bad credentials"})
        )
        client = GitHubClient(token="t")

        with pytest.raises(GitHubAPIError) as exc_info:
            client.get("/user")
        assert "GITHUB_TOKEN" in exc_info.value.message
        assert "gh" in exc_info.value.message


# ── GET Paginated ────────────────────────────────────────────────────────────


class TestGetPaginated:
    @patch("urllib.request.urlopen")
    def test_follows_link_headers(self, mock_urlopen: MagicMock) -> None:
        page1 = _mock_response(
            [{"id": 1}],
            headers={"Link": '<https://api.github.com/repos?page=2>; rel="next"'},
        )
        page2 = _mock_response([{"id": 2}])
        mock_urlopen.side_effect = [page1, page2]

        client = GitHubClient(token="t")
        items = client.get_paginated("/repos")

        assert len(items) == 2
        assert items[0]["id"] == 1
        assert items[1]["id"] == 2
        assert mock_urlopen.call_count == 2

    @patch("urllib.request.urlopen")
    def test_respects_max_pages(self, mock_urlopen: MagicMock) -> None:
        pages = []
        for i in range(5):
            pages.append(
                _mock_response(
                    [{"id": i}],
                    headers={
                        "Link": f'<https://api.github.com/repos?page={i + 2}>; rel="next"'
                    },
                )
            )
        mock_urlopen.side_effect = pages

        client = GitHubClient(token="t")
        items = client.get_paginated("/repos", max_pages=3)

        assert len(items) == 3
        assert mock_urlopen.call_count == 3

    @patch("urllib.request.urlopen")
    def test_stops_when_no_link_header(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response([{"id": 1}])
        client = GitHubClient(token="t")

        items = client.get_paginated("/repos")
        assert len(items) == 1
        assert mock_urlopen.call_count == 1


# ── PUT / DELETE ─────────────────────────────────────────────────────────────


class TestMutations:
    @patch("urllib.request.urlopen")
    def test_put_sends_put_method(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(status=204)
        client = GitHubClient(token="t")

        result = client.put("/user/starred/owner/repo")

        req = mock_urlopen.call_args[0][0]
        assert req.method == "PUT"
        assert result is True

    @patch("urllib.request.urlopen")
    def test_delete_sends_delete_method(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(status=204)
        client = GitHubClient(token="t")

        result = client.delete("/user/starred/owner/repo")

        req = mock_urlopen.call_args[0][0]
        assert req.method == "DELETE"
        assert result is True

    @patch("urllib.request.urlopen")
    def test_put_error_raises(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = _http_error(
            403, json.dumps({"message": "Forbidden"})
        )
        client = GitHubClient(token="t")

        with pytest.raises(GitHubAPIError) as exc_info:
            client.put("/user/starred/owner/repo")
        assert exc_info.value.status_code == 403


# ── GraphQL ──────────────────────────────────────────────────────────────────


class TestGraphQL:
    @patch("urllib.request.urlopen")
    def test_posts_to_graphql_endpoint(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(
            {"data": {"viewer": {"login": "rick"}}}
        )
        client = GitHubClient(token="t")

        result = client.graphql("{ viewer { login } }")

        req = mock_urlopen.call_args[0][0]
        assert req.method == "POST"
        assert "graphql" in req.full_url
        body = json.loads(req.data)
        assert body["query"] == "{ viewer { login } }"
        assert result["data"]["viewer"]["login"] == "rick"

    @patch("urllib.request.urlopen")
    def test_sends_variables(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(
            {"data": {"repository": {"name": "test"}}}
        )
        client = GitHubClient(token="t")

        client.graphql(
            "query($owner: String!) { repository(owner: $owner) { name } }",
            variables={"owner": "rick"},
        )

        req = mock_urlopen.call_args[0][0]
        body = json.loads(req.data)
        assert body["variables"] == {"owner": "rick"}

    def test_requires_authentication(self, monkeypatch: pytest.MonkeyPatch) -> None:
        client = GitHubClient.__new__(GitHubClient)
        client._token = None
        client._config = GithubConfig()

        with pytest.raises(GitHubAPIError) as exc_info:
            client.graphql("{ viewer { login } }")
        assert exc_info.value.status_code == 401
        assert "authentication" in exc_info.value.message.lower()

    @patch("urllib.request.urlopen")
    def test_graphql_error_in_response(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(
            {"errors": [{"message": "Field 'foo' not found"}]}
        )
        client = GitHubClient(token="t")

        with pytest.raises(GitHubAPIError) as exc_info:
            client.graphql("{ foo }")
        assert "GraphQL error" in exc_info.value.message


# ── Rate Limit ───────────────────────────────────────────────────────────────


class TestCheckRateLimit:
    @patch("urllib.request.urlopen")
    def test_returns_rate_limit_data(self, mock_urlopen: MagicMock) -> None:
        rate_data = {
            "resources": {"core": {"limit": 5000, "remaining": 4990, "reset": 9999}}
        }
        mock_urlopen.return_value = _mock_response(rate_data)
        client = GitHubClient(token="t")

        result = client.check_rate_limit()
        assert result["resources"]["core"]["remaining"] == 4990


# ── Link Header Parsing ─────────────────────────────────────────────────────


class TestParseLinkHeader:
    def test_parses_next_and_last(self) -> None:
        header = (
            '<https://api.github.com/repos?page=2>; rel="next", '
            '<https://api.github.com/repos?page=5>; rel="last"'
        )
        links = _parse_link_header(header)
        assert links["next"] == "https://api.github.com/repos?page=2"
        assert links["last"] == "https://api.github.com/repos?page=5"

    def test_empty_string(self) -> None:
        assert _parse_link_header("") == {}


# ── GitHubAPIError ───────────────────────────────────────────────────────────


class TestGitHubAPIError:
    def test_attributes(self) -> None:
        err = GitHubAPIError(404, "Not Found", "https://api.github.com/x")
        assert err.status_code == 404
        assert err.message == "Not Found"
        assert err.url == "https://api.github.com/x"
        assert "404" in str(err)
        assert "Not Found" in str(err)
