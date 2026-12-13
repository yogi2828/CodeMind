"""LLM provider abstraction for Ollama and OpenAI-compatible local endpoints."""

from __future__ import annotations

import asyncio
import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.errors import AppError

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw_usage: dict[str, int] = field(default_factory=dict)


@dataclass
class LLMHealthStatus:
    ok: bool
    provider: str
    model_name: str
    latency_ms: int
    available_models: list[str]
    message: str


class LLMProvider(ABC):
    """Abstract local/self-hosted LLM provider."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def health_check(self) -> LLMHealthStatus:
        """Verify provider connectivity and model availability."""

    @abstractmethod
    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> LLMResponse:
        """Generate a completion from the configured model."""

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, LLMResponse]:
        """Generate and strictly validate a Pydantic structured output with one repair retry."""
        resp = await self.generate(system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.1)
        try:
            parsed = extract_json_and_validate(resp.content, schema)
            return parsed, resp
        except AppError as first_err:
            if first_err.code not in {"llm_invalid_json", "llm_schema_validation_failed"}:
                raise
            repair_prompt = (
                f"{user_prompt}\n\n"
                f"Your previous JSON output failed {schema.__name__} validation:\n"
                f"{first_err.message}\n"
                f"Return ONLY corrected valid JSON matching the exact schema."
            )
            resp2 = await self.generate(
                system_prompt=system_prompt,
                user_prompt=repair_prompt,
                temperature=0.05,
            )
            parsed2 = extract_json_and_validate(resp2.content, schema)
            return parsed2, resp2


def extract_json_and_validate(raw_text: str, schema: type[T]) -> T:
    """Extract JSON block from model output and validate against a Pydantic schema."""
    text = raw_text.strip()
    if text.startswith("```"):
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if match:
            text = match.group(1).strip()

    # Fallback: find outermost JSON object
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AppError(
            "llm_invalid_json",
            f"Model output was not valid JSON for {schema.__name__}: {exc}",
            502,
        ) from exc

    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise AppError(
            "llm_schema_validation_failed",
            f"Model JSON failed {schema.__name__} validation: {exc}",
            502,
        ) from exc


class OllamaProvider(LLMProvider):
    """Local Ollama HTTP adapter (/api/tags and /api/chat)."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model_name: str,
        timeout_seconds: int = 120,
        context_window: int = 8192,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.context_window = context_window
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            connect=10.0,
            read=float(self.timeout_seconds),
            write=30.0,
            pool=10.0,
        )
        return httpx.AsyncClient(timeout=timeout, transport=self._transport)

    async def health_check(self) -> LLMHealthStatus:
        start = time.monotonic()
        try:
            async with self._client() as client:
                resp = await client.get(f"{self.base_url}/api/tags")
            latency_ms = int((time.monotonic() - start) * 1000)
            if resp.status_code >= 400:
                return LLMHealthStatus(
                    ok=False,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    latency_ms=latency_ms,
                    available_models=[],
                    message=f"Ollama returned HTTP {resp.status_code} at {self.base_url}.",
                )
            models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
            model_aliases = (
                {self.model_name, f"{self.model_name}:latest"}
                if ":" not in self.model_name
                else {self.model_name}
            )
            if self.model_name and not (model_aliases & set(models)):
                return LLMHealthStatus(
                    ok=False,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    latency_ms=latency_ms,
                    available_models=models,
                    message=(
                        f"Ollama is reachable, but model '{self.model_name}' is not pulled. "
                        f"Run: ollama pull {self.model_name}"
                    ),
                )
            return LLMHealthStatus(
                ok=True,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=models,
                message="Ollama is reachable and configured model is ready.",
            )
        except httpx.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMHealthStatus(
                ok=False,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=[],
                message=(
                    f"Cannot reach Ollama at {self.base_url} ({exc.__class__.__name__}). "
                    "Start Ollama locally (`ollama serve`) or configure an OpenAI-compatible endpoint in Settings."
                ),
            )

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> LLMResponse:
        if not self.model_name:
            raise AppError(
                "model_not_configured",
                "No AI model name is configured. Set OLLAMA_MODEL in Settings before starting AI stages.",
                400,
            )
        start = time.monotonic()
        chunks: list[str] = []
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        try:
            async with self._client() as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "stream": True,
                        "format": "json",
                        "keep_alive": "10m",
                        "options": {
                            "temperature": temperature,
                            "num_ctx": self.context_window,
                            "num_predict": 2048,
                        },
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                ) as resp:
                    if resp.status_code >= 400:
                        body_bytes = await resp.aread()
                        err_text = body_bytes.decode("utf-8", errors="replace")[:300]
                        raise AppError(
                            "llm_request_failed",
                            f"Ollama returned status {resp.status_code}: {err_text}",
                            502,
                        )
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            part = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        msg = part.get("message", {})
                        if isinstance(msg, dict) and msg.get("content"):
                            chunks.append(str(msg["content"]))
                        if part.get("done"):
                            if isinstance(part.get("prompt_eval_count"), int):
                                prompt_tokens = part["prompt_eval_count"]
                            if isinstance(part.get("eval_count"), int):
                                completion_tokens = part["eval_count"]
        except httpx.ReadTimeout as exc:
            raise AppError(
                "llm_timeout",
                (
                    f"Ollama at {self.base_url} is running, but model '{self.model_name}' timed out "
                    f"after {self.timeout_seconds}s (common during first CPU load or large context). "
                    "Increase Request Timeout in Settings or retry to resume."
                ),
                504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                "llm_unavailable",
                f"Ollama endpoint at {self.base_url} is unreachable ({exc.__class__.__name__}). "
                "Verify Ollama is running (`ollama serve`) and resume the task.",
                503,
            ) from exc

        latency_ms = int((time.monotonic() - start) * 1000)
        content = "".join(chunks)
        usage = {}
        if isinstance(prompt_tokens, int):
            usage["prompt_tokens"] = prompt_tokens
        if isinstance(completion_tokens, int):
            usage["completion_tokens"] = completion_tokens

        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else None,
            raw_usage=usage,
        )


def _redact_api_secrets(text: str) -> str:
    """Scrub API keys from upstream error messages before logging or surfacing."""
    pattern = r"(AQ\.[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z_\-]{12,}|sk-[A-Za-z0-9_\-]{12,})"
    return re.sub(pattern, "[REDACTED_KEY]", text)


class OpenAICompatibleProvider(LLMProvider):
    """Adapter for any OpenAI-compatible local server (vLLM, LM Studio, llama.cpp)."""

    provider_name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model_name: str,
        api_key: str = "",
        timeout_seconds: int = 120,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _client(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            connect=10.0,
            read=float(self.timeout_seconds),
            write=30.0,
            pool=10.0,
        )
        return httpx.AsyncClient(timeout=timeout, transport=self._transport)

    async def health_check(self) -> LLMHealthStatus:
        start = time.monotonic()
        if not self.base_url:
            return LLMHealthStatus(
                ok=False,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=0,
                available_models=[],
                message="OpenAI-compatible base URL is not configured.",
            )
        try:
            async with self._client() as client:
                resp = await client.get(f"{self.base_url}/v1/models", headers=self._headers())
            latency_ms = int((time.monotonic() - start) * 1000)
            if resp.status_code >= 400:
                return LLMHealthStatus(
                    ok=False,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    latency_ms=latency_ms,
                    available_models=[],
                    message=f"Endpoint returned HTTP {resp.status_code}.",
                )
            models = [m.get("id", "") for m in resp.json().get("data", []) if m.get("id")]
            return LLMHealthStatus(
                ok=True,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=models,
                message="OpenAI-compatible endpoint is reachable.",
            )
        except httpx.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMHealthStatus(
                ok=False,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=[],
                message=f"Cannot reach endpoint at {self.base_url} ({exc.__class__.__name__}).",
            )

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> LLMResponse:
        if not self.base_url or not self.model_name:
            raise AppError(
                "model_not_configured",
                "OpenAI-compatible base URL and model name must be configured.",
                400,
            )
        start = time.monotonic()
        try:
            async with self._client() as client:
                resp = await client.post(
                    f"{self.base_url}/v1/chat/completions",
                    headers=self._headers(),
                    json={
                        "model": self.model_name,
                        "temperature": temperature,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
        except httpx.HTTPError as exc:
            raise AppError(
                "llm_unavailable",
                f"OpenAI-compatible server at {self.base_url} is unreachable ({exc.__class__.__name__}).",
                503,
            ) from exc

        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code >= 400:
            raise AppError(
                "llm_request_failed",
                f"Model server returned status {resp.status_code}: {_redact_api_secrets(resp.text[:300])}",
                502,
            )
        data = resp.json()
        choices = data.get("choices", [])
        content = choices[0]["message"]["content"] if choices else ""
        usage = data.get("usage", {})
        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            raw_usage={k: int(v) for k, v in usage.items() if isinstance(v, int)},
        )


class GeminiProvider(LLMProvider):
    """Google Gemini API adapter (/v1beta/models and :generateContent using x-goog-api-key header)."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        model_name: str = "gemini-2.5-flash",
        api_key: str = "",
        timeout_seconds: int = 120,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = (model_name or "gemini-2.5-flash").removeprefix("models/")
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }

    def _client(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            connect=10.0,
            read=float(self.timeout_seconds),
            write=30.0,
            pool=10.0,
        )
        return httpx.AsyncClient(timeout=timeout, transport=self._transport)

    async def health_check(self) -> LLMHealthStatus:
        start = time.monotonic()
        if not self.api_key:
            return LLMHealthStatus(
                ok=False,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=0,
                available_models=["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
                message="Gemini API key is not configured. Save one in Settings or set GEMINI_API_KEY in .env.",
            )
        try:
            async with self._client() as client:
                resp = await client.get(f"{self.base_url}/models", headers=self._headers())
            latency_ms = int((time.monotonic() - start) * 1000)
            if resp.status_code >= 400:
                return LLMHealthStatus(
                    ok=False,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    latency_ms=latency_ms,
                    available_models=[],
                    message=f"Gemini API returned HTTP {resp.status_code}: {_redact_api_secrets(resp.text[:220])}",
                )
            raw_models = resp.json().get("models", [])
            models = [
                str(m.get("name", "")).removeprefix("models/")
                for m in raw_models
                if isinstance(m, dict)
                and "generateContent" in (m.get("supportedGenerationMethods") or [])
                and "gemini" in str(m.get("name", "")).lower()
            ]
            preferred = [m for m in models if any(p in m for p in ("2.5-flash", "2.5-pro", "2.0-flash"))]
            display_models = (preferred + [m for m in models if m not in preferred])[:16]
            return LLMHealthStatus(
                ok=True,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=display_models or ["gemini-2.5-flash", "gemini-2.5-pro"],
                message=f"Gemini API is reachable and ready ({self.model_name}).",
            )
        except httpx.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMHealthStatus(
                ok=False,
                provider=self.provider_name,
                model_name=self.model_name,
                latency_ms=latency_ms,
                available_models=[],
                message=f"Cannot reach Gemini API ({exc.__class__.__name__}).",
            )

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> LLMResponse:
        if not self.api_key:
            raise AppError(
                "model_not_configured",
                "Gemini API key is not configured. Save it in Settings or set GEMINI_API_KEY in .env.",
                400,
            )
        if not self.model_name:
            raise AppError("model_not_configured", "Gemini model name is not configured.", 400)

        start = time.monotonic()
        model_id = self.model_name.removeprefix("models/")
        candidate_models = [model_id, model_id]
        if model_id == "gemini-2.5-flash":
            candidate_models.append("gemini-2.0-flash")

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
            },
        }
        resp: httpx.Response | None = None
        used_model = model_id
        for attempt_idx, try_model in enumerate(candidate_models):
            used_model = try_model
            try:
                async with self._client() as client:
                    resp = await client.post(
                        f"{self.base_url}/models/{try_model}:generateContent",
                        headers=self._headers(),
                        json=payload,
                    )
            except httpx.ReadTimeout as exc:
                if attempt_idx < len(candidate_models) - 1:
                    await asyncio.sleep(0.5 * (attempt_idx + 1))
                    continue
                raise AppError(
                    "llm_timeout",
                    f"Gemini API request for '{try_model}' timed out after {self.timeout_seconds}s.",
                    504,
                ) from exc
            except httpx.HTTPError as exc:
                raise AppError(
                    "llm_unavailable",
                    f"Gemini API endpoint is unreachable ({exc.__class__.__name__}).",
                    503,
                ) from exc

            if resp.status_code in {429, 500, 502, 503, 504} and attempt_idx < len(candidate_models) - 1:
                await asyncio.sleep(0.6 * (attempt_idx + 1))
                continue
            break

        assert resp is not None
        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code >= 400:
            raise AppError(
                "llm_request_failed",
                f"Gemini API returned status {resp.status_code}: {_redact_api_secrets(resp.text[:300])}",
                502,
            )

        data = resp.json()
        candidates = data.get("candidates", [])
        text_parts: list[str] = []
        if candidates and isinstance(candidates[0], dict):
            parts = candidates[0].get("content", {}).get("parts", [])
            for p in parts:
                if isinstance(p, dict) and p.get("text") and not p.get("thought"):
                    text_parts.append(str(p["text"]))
        content = "".join(text_parts)
        usage = data.get("usageMetadata", {})
        prompt_tokens = usage.get("promptTokenCount") if isinstance(usage, dict) else None
        completion_tokens = usage.get("candidatesTokenCount") if isinstance(usage, dict) else None
        raw_usage: dict[str, int] = {}
        if isinstance(prompt_tokens, int):
            raw_usage["prompt_tokens"] = prompt_tokens
        if isinstance(completion_tokens, int):
            raw_usage["completion_tokens"] = completion_tokens

        return LLMResponse(
            content=content,
            model=used_model,
            provider=self.provider_name,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=completion_tokens if isinstance(completion_tokens, int) else None,
            raw_usage=raw_usage,
        )


def build_llm_provider(
    *,
    provider: str,
    ollama_base_url: str,
    openai_compat_base_url: str,
    model_name: str,
    timeout_seconds: int = 120,
    context_window: int = 8192,
    openai_api_key: str = "",
    gemini_api_key: str = "",
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta",
) -> LLMProvider:
    if provider == "gemini":
        return GeminiProvider(
            base_url=gemini_base_url,
            model_name=model_name or "gemini-2.5-flash",
            api_key=gemini_api_key,
            timeout_seconds=timeout_seconds,
        )
    if provider == "openai_compatible":
        return OpenAICompatibleProvider(
            base_url=openai_compat_base_url,
            model_name=model_name,
            api_key=openai_api_key,
            timeout_seconds=timeout_seconds,
        )
    return OllamaProvider(
        base_url=ollama_base_url,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        context_window=context_window,
    )
