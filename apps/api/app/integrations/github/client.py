"""Typed async GitHub REST client with pagination, rate-limit handling, and OAuth exchange."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

GITHUB_API_BASE = "https://api.github.com"
GITHUB_OAUTH_BASE = "https://github.com/login/oauth"


class GitHubClient:
    """Async GitHub REST API wrapper."""

    def __init__(
        self,
        access_token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = access_token
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CodeMind-App",
        }
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=20.0,
            transport=self._transport,
        )

    @staticmethod
    def build_authorize_url(state: str) -> str:
        settings = get_settings()
        if not settings.github_client_id:
            raise AppError(
                "github_not_configured",
                "GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET must be set for GitHub OAuth.",
                400,
            )
        callback_url = f"{settings.backend_url.rstrip('/')}/api/v1/auth/github/callback"
        params = urlencode(
            {
                "client_id": settings.github_client_id,
                "redirect_uri": callback_url,
                "scope": settings.github_oauth_scope,
                "state": state,
                "allow_signup": "true",
            }
        )
        return f"{GITHUB_OAUTH_BASE}/authorize?{params}"

    async def exchange_code_for_token(self, code: str) -> tuple[str, str]:
        """Exchange OAuth authorization code for (access_token, scope)."""
        settings = get_settings()
        if not settings.github_client_id or not settings.github_client_secret:
            raise AppError("github_not_configured", "GitHub OAuth credentials are missing.", 400)

        callback_url = f"{settings.backend_url.rstrip('/')}/api/v1/auth/github/callback"
        async with self._client() as client:
            resp = await client.post(
                f"{GITHUB_OAUTH_BASE}/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "code": code,
                    "redirect_uri": callback_url,
                },
            )
        if resp.status_code >= 400:
            raise AppError("github_oauth_error", "Failed to exchange GitHub OAuth code.", 502)
        payload = resp.json()
        if "error" in payload:
            raise AppError(
                "github_oauth_error",
                payload.get("error_description") or payload["error"],
                400,
            )
        token = payload.get("access_token", "")
        if not token:
            raise AppError("github_oauth_error", "GitHub did not return an access token.", 502)
        return token, payload.get("scope", "")

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{GITHUB_API_BASE}{path}" if path.startswith("/") else path
        async with self._client() as client:
            resp = await client.request(method, url, headers=self._headers(), **kwargs)

        if resp.status_code == 401:
            raise AppError("github_unauthorized", "GitHub token is invalid or revoked.", 401)
        if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
            raise AppError("github_rate_limited", "GitHub API rate limit exceeded. Retry later.", 429)
        if resp.status_code == 404:
            raise AppError("github_not_found", "GitHub resource not found or unauthorized.", 404)
        if resp.status_code >= 400:
            detail = "GitHub API request failed."
            try:
                err_json = resp.json()
                detail = err_json.get("message", detail)
            except ValueError:
                pass  # noqa: S110
            raise AppError("github_api_error", detail, 502)
        return resp.json()

    async def get_authenticated_user(self) -> dict[str, Any]:
        data = await self._request("GET", "/user")
        return dict(data)

    async def list_repositories(self, page: int = 1, per_page: int = 50) -> list[dict[str, Any]]:
        data = await self._request(
            "GET",
            "/user/repos",
            params={
                "sort": "updated",
                "direction": "desc",
                "per_page": min(per_page, 100),
                "page": page,
                "affiliation": "owner,collaborator,organization_member",
            },
        )
        return list(data)

    async def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        data = await self._request("GET", f"/repos/{owner}/{repo}")
        return dict(data)

    async def list_branches(self, owner: str, repo: str) -> list[dict[str, Any]]:
        data = await self._request("GET", f"/repos/{owner}/{repo}/branches", params={"per_page": 50})
        return list(data)

    async def get_issue(self, owner: str, repo: str, issue_number: int) -> dict[str, Any]:
        data = await self._request("GET", f"/repos/{owner}/{repo}/issues/{issue_number}")
        return dict(data)

    async def create_pull_request(
        self,
        *,
        owner: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
        draft: bool = True,
    ) -> dict[str, Any]:
        if head == base:
            raise AppError("invalid_pr_branch", "Head branch cannot match base branch.", 400)
        data = await self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls",
            json={
                "title": title,
                "body": body,
                "head": head,
                "base": base,
                "draft": draft,
            },
        )
        return dict(data)
