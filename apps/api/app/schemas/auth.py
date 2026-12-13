"""Authentication and GitHub connection schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    status: str
    created_at: datetime


class AuthMeResponse(BaseModel):
    authenticated: bool
    user: UserResponse | None = None
    csrf_token: str | None = None
    demo_mode_enabled: bool = False
    github_oauth_configured: bool = False


class DemoLoginRequest(BaseModel):
    display_name: str = Field(default="Local Developer", min_length=1, max_length=100)
    email: str = Field(default="developer@codemind.local", min_length=3, max_length=255)


class GitHubConnectionResponse(BaseModel):
    id: str
    provider_user_id: str
    github_login: str
    installation_id: str | None = None
    permissions: dict[str, Any] = Field(default_factory=dict)
    status: str
    created_at: datetime
    updated_at: datetime


class GitHubStartResponse(BaseModel):
    authorize_url: str
    state: str
