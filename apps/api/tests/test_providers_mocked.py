"""Mocked HTTP boundary tests for OllamaProvider and GitHubClient."""

from __future__ import annotations

import json

import httpx
import pytest

from app.agents.llm_provider import GeminiProvider, OllamaProvider
from app.core.errors import AppError
from app.integrations.github.client import GitHubClient
from app.schemas.agents import RepoMap


@pytest.mark.asyncio
async def test_ollama_provider_health_and_structured_output() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5-coder:7b"}]})
        if request.url.path == "/api/chat":
            payload_json = json.dumps(
                {
                    "commit_sha": "abc123",
                    "languages": {"python": 2},
                    "manifests": ["pyproject.toml"],
                    "entry_points": [],
                    "test_files": ["tests/test_app.py"],
                    "architecture_summary": "Small Python app",
                    "relevant_files": ["app.py"],
                }
            )
            ndjson = (
                json.dumps({"message": {"content": payload_json[:20]}, "done": False})
                + "\n"
                + json.dumps(
                    {
                        "message": {"content": payload_json[20:]},
                        "done": True,
                        "prompt_eval_count": 42,
                        "eval_count": 18,
                    }
                )
                + "\n"
            )
            return httpx.Response(200, text=ndjson)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model_name="qwen2.5-coder:7b",
        transport=transport,
    )
    health = await provider.health_check()
    assert health.ok is True
    assert "qwen2.5-coder:7b" in health.available_models

    parsed, resp = await provider.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        schema=RepoMap,
    )
    assert parsed.commit_sha == "abc123"
    assert resp.prompt_tokens == 42
    assert resp.completion_tokens == 18

    missing_model = OllamaProvider(
        base_url="http://localhost:11434",
        model_name="nonexistent:latest",
        transport=transport,
    )
    health_missing = await missing_model.health_check()
    assert health_missing.ok is False
    assert "ollama pull nonexistent:latest" in health_missing.message


@pytest.mark.asyncio
async def test_ollama_unreachable_reports_setup_error() -> None:
    def fail_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    provider = OllamaProvider(
        base_url="http://127.0.0.1:19999",
        model_name="qwen2.5-coder:7b",
        transport=httpx.MockTransport(fail_handler),
    )
    health = await provider.health_check()
    assert health.ok is False
    assert "Cannot reach Ollama" in health.message


@pytest.mark.asyncio
async def test_ollama_read_timeout_reports_clear_timeout_error() -> None:
    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    provider = OllamaProvider(
        base_url="http://127.0.0.1:11434",
        model_name="qwen2.5-coder:1.5b",
        timeout_seconds=120,
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(AppError) as exc:
        await provider.generate(system_prompt="sys", user_prompt="usr")
    assert exc.value.code == "llm_timeout"
    assert "timed out after 120s" in exc.value.message


@pytest.mark.asyncio
async def test_small_model_schema_coercion_and_repair_retry() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            # First call omits required summary
            bad = json.dumps({"steps": ["step 1"]})
            return httpx.Response(200, text=json.dumps({"message": {"content": bad}, "done": True}) + "\n")
        # Second (repair) call uses small-model quirks ("1", True) that coercion handles cleanly
        fixed = json.dumps(
            {
                "summary": "Repaired plan",
                "steps": "Single step string",
                "estimated_complexity": "1",
                "requires_human_input": True,
            }
        )
        return httpx.Response(200, text=json.dumps({"message": {"content": fixed}, "done": True}) + "\n")

    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model_name="qwen2.5-coder:1.5b",
        transport=httpx.MockTransport(handler),
    )
    from app.schemas.agents import ImplementationPlan

    plan, _ = await provider.generate_structured(system_prompt="sys", user_prompt="usr", schema=ImplementationPlan)
    assert calls == 2
    assert plan.summary == "Repaired plan"
    assert plan.estimated_complexity == "low"
    assert plan.steps == ["Single step string"]
    assert len(plan.requires_human_input) == 1


@pytest.mark.asyncio
async def test_github_client_repos_pr_and_error_handling() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/user/repos":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 101,
                        "name": "demo",
                        "full_name": "octo/demo",
                        "owner": {"login": "octo"},
                        "default_branch": "main",
                        "private": False,
                        "clone_url": "https://github.com/octo/demo.git",
                    }
                ],
            )
        if request.url.path == "/repos/octo/demo/pulls":
            return httpx.Response(
                201,
                json={"id": 500, "number": 7, "html_url": "https://github.com/octo/demo/pull/7"},
            )
        if request.url.path == "/user":
            return httpx.Response(403, headers={"X-RateLimit-Remaining": "0"}, json={"message": "rate limit"})
        return httpx.Response(404)

    client = GitHubClient(access_token="gho_test", transport=httpx.MockTransport(handler))
    repos = await client.list_repositories()
    assert len(repos) == 1
    assert repos[0]["full_name"] == "octo/demo"

    pr = await client.create_pull_request(
        owner="octo",
        repo="demo",
        title="Fix bug",
        body="Body",
        head="codemind/task-1234-fix",
        base="main",
        draft=True,
    )
    assert pr["number"] == 7

    with pytest.raises(AppError) as exc_same:
        await client.create_pull_request(
            owner="octo",
            repo="demo",
            title="Bad",
            body="Body",
            head="main",
            base="main",
        )
    assert exc_same.value.code == "invalid_pr_branch"

    with pytest.raises(AppError) as exc_rate:
        await client.get_authenticated_user()
    assert exc_rate.value.code == "github_rate_limited"


@pytest.mark.asyncio
async def test_gemini_provider_headers_structured_output_and_key_redaction() -> None:
    seen_headers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("x-goog-api-key", ""))
        assert "key=" not in str(request.url)
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "models/gemini-2.5-flash",
                            "supportedGenerationMethods": ["generateContent"],
                        }
                    ]
                },
            )
        if ":generateContent" in request.url.path:
            payload = {
                "commit_sha": "def456",
                "languages": {"python": 1},
                "manifests": ["pyproject.toml"],
                "entry_points": [],
                "test_files": [],
                "architecture_summary": "Gemini synthesized map",
                "relevant_files": ["src/app.py"],
            }
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}],
                    "usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 19},
                },
            )
        return httpx.Response(404)

    provider = GeminiProvider(
        model_name="gemini-2.5-flash",
        api_key="AQ.TestSecretKeyForHeaderCheck12345",
        transport=httpx.MockTransport(handler),
    )
    health = await provider.health_check()
    assert health.ok is True
    assert "gemini-2.5-flash" in health.available_models

    repo_map, resp = await provider.generate_structured(
        system_prompt="sys", user_prompt="usr", schema=RepoMap
    )
    assert repo_map.architecture_summary == "Gemini synthesized map"
    assert resp.prompt_tokens == 42
    assert resp.completion_tokens == 19
    assert all(h == "AQ.TestSecretKeyForHeaderCheck12345" for h in seen_headers)


@pytest.mark.asyncio
async def test_gemini_transient_503_retries_and_recovers() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": {"code": 503, "message": "high demand"}})
        payload = {
            "commit_sha": "abc",
            "languages": {"python": 1},
            "manifests": [],
            "entry_points": [],
            "test_files": [],
            "architecture_summary": "Recovered on retry",
            "relevant_files": [],
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    provider = GeminiProvider(
        model_name="gemini-2.5-flash",
        api_key="AQ.TestRetryKey",
        transport=httpx.MockTransport(handler),
    )
    repo_map, _ = await provider.generate_structured(system_prompt="s", user_prompt="u", schema=RepoMap)
    assert attempts == 2
    assert repo_map.architecture_summary == "Recovered on retry"
