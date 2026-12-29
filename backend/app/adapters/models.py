"""Single-target structured completions. No credentials, tools or routing decisions in prompts."""

import asyncio
import json
import re
from abc import ABC, abstractmethod
from contextvars import ContextVar
from functools import lru_cache

import httpx

from backend.app.core.config import settings
from backend.app.core.errors import LARAError


class ModelError(LARAError):
    def __init__(self, message, code="MODEL_UNAVAILABLE", status_code=503):
        super().__init__(message=message, code=code, status_code=status_code)


usage: ContextVar[dict | None] = ContextVar("model_usage", default=None)


def parse_object(raw):
    if isinstance(raw, str):
        raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip(), flags=re.IGNORECASE)
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                return value
        except (ValueError, RecursionError):
            pass
    raise ModelError("The model did not return a JSON object.", "INVALID_MODEL_OUTPUT", 502)


class BaseModelAdapter(ABC):
    @abstractmethod
    async def generate_structured(self, system_prompt, user_prompt, schema=None) -> dict: ...


def _failure(status):
    if status in {401, 403}:
        return ModelError("The configured model rejected its credentials.", "MODEL_ACCESS_DENIED")
    if status == 404:
        return ModelError(
            "The model or endpoint was not found. Check the server profile.", "MODEL_NOT_FOUND"
        )
    if status == 429:
        return ModelError("Model rate limit reached. Retry later.", "MODEL_RATE_LIMIT", 429)
    if status in {400, 413, 422}:
        return ModelError(
            "Model request rejected. Check model, context size and output format.",
            "MODEL_REQUEST_REJECTED",
            502,
        )
    return ModelError("The configured model service is unavailable.")


class ChatAdapter(BaseModelAdapter):
    """Ollama, OpenAI-compatible Chat Completions and Anthropic Messages."""

    def __init__(self, config=settings):
        self.config = config
        self.provider = config.LARA_MODEL_PROVIDER
        self.model_id = config.LARA_MODEL
        self.base_url = config.LARA_MODEL_BASE_URL.rstrip("/")

    def request(self, system_prompt, user_prompt, schema):
        cfg = self.config
        headers = {"Accept": "application/json"}
        if cfg.LARA_MODEL_API_KEY:
            headers["Authorization"] = f"Bearer {cfg.LARA_MODEL_API_KEY}"
        fmt = cfg.LARA_MODEL_FORMAT
        if schema and fmt != "json_schema":
            system_prompt += "\nReturn JSON conforming to this schema: " + json.dumps(schema)
        system_prompt += "\nOutput exactly one JSON object. No markdown or commentary."
        body = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        if self.provider == "ollama":
            body.update(
                think=False,
                keep_alive="2m",
                options={
                    "temperature": 0,
                    "num_predict": cfg.LARA_MODEL_MAX_TOKENS,
                    "num_ctx": cfg.LARA_MODEL_CONTEXT_SIZE,
                },
            )
            if fmt != "text":
                body["format"] = schema if schema and fmt == "json_schema" else "json"
            return "/api/chat", headers, body
        if self.provider == "anthropic":
            headers = {"x-api-key": cfg.LARA_MODEL_API_KEY, "anthropic-version": "2023-06-01"}
            body["system"] = body["messages"].pop(0)["content"]
            body["max_tokens"] = cfg.LARA_MODEL_MAX_TOKENS
            if schema and fmt == "json_schema":
                body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
            return "/messages", headers, body
        token_key = (
            "max_completion_tokens"
            if self.base_url == "https://api.openai.com/v1"
            else "max_tokens"
        )
        body[token_key] = cfg.LARA_MODEL_MAX_TOKENS
        if schema and fmt == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "lara_output", "strict": True, "schema": schema},
            }
        elif fmt != "text":
            body["response_format"] = {"type": "json_object"}
        return "/chat/completions", headers, body

    async def generate_structured(self, system_prompt, user_prompt, schema=None):
        usage.set(None)
        path, headers, body = self.request(system_prompt, user_prompt, schema)
        timeout = self.config.LARA_MODEL_TIMEOUT_SECONDS
        try:
            async with (
                asyncio.timeout(timeout),
                httpx.AsyncClient(timeout=timeout, trust_env=False) as client,
            ):
                async with client.stream(
                    "POST", self.base_url + path, headers=headers, json=body
                ) as response:
                    if not 200 <= response.status_code < 300:
                        raise _failure(response.status_code)
                    payload = bytearray()
                    async for block in response.aiter_bytes():
                        payload.extend(block)
                        if len(payload) > 1048576:
                            raise ModelError(
                                "Model response exceeded its size limit.",
                                "MODEL_OUTPUT_TOO_LARGE",
                                502,
                            )
            data = json.loads(payload)
            if self.provider == "ollama":
                raw = data["message"]["content"]
                stats = {
                    "input_tokens": data.get("prompt_eval_count"),
                    "output_tokens": data.get("eval_count"),
                }
            elif self.provider == "anthropic":
                raw = next(c["text"] for c in data["content"] if c["type"] == "text")
                stats = data.get("usage") or {}
            else:
                raw = data["choices"][0]["message"]["content"]
                info = data.get("usage") or {}
                stats = {
                    "input_tokens": info.get("prompt_tokens"),
                    "output_tokens": info.get("completion_tokens"),
                }
            usage.set(
                {
                    k: stats[k]
                    for k in ("input_tokens", "output_tokens")
                    if isinstance(stats.get(k), int)
                }
            )
            return parse_object(raw)
        except (TimeoutError, httpx.TimeoutException):
            raise ModelError(
                "The model timed out. Retry or choose a smaller model.", "MODEL_TIMEOUT", 504
            ) from None
        except httpx.RequestError:
            raise ModelError(
                "Cannot reach the configured model service. Check its server and endpoint."
            ) from None
        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            StopIteration,
            RecursionError,
        ):
            raise ModelError(
                "Unexpected model response format.", "INVALID_MODEL_OUTPUT", 502
            ) from None


class RulesAdapter(BaseModelAdapter):
    """The explicit rules profile never impersonates a completion."""

    async def generate_structured(self, system_prompt, user_prompt, schema=None):
        raise ModelError(
            "Language model inference is off in the rules profile.", "INFERENCE_DISABLED"
        )


@lru_cache(maxsize=1)
def get_model_adapter():
    if settings.LARA_MODEL_PROVIDER == "vertex":
        from backend.app.adapters.vertex_ai import VertexAIGeminiAdapter

        return VertexAIGeminiAdapter(
            settings.GOOGLE_CLOUD_PROJECT, settings.VERTEX_AI_LOCATION, settings.LARA_MODEL
        )
    if settings.LARA_MODEL_PROVIDER == "rules":
        return RulesAdapter()
    return ChatAdapter()


def model_status():
    """Local availability uses the model catalogue. Hosted readiness never spends tokens."""
    provider = settings.LARA_MODEL_PROVIDER
    state = {
        "provider": provider,
        "model": settings.LARA_MODEL,
        "status": "configured",
        "max_classification": settings.LARA_MODEL_MAX_CLASSIFICATION,
    }
    if provider == "rules":
        state.update(status="rules_only")
    elif provider == "ollama":
        try:
            headers = {}
            if settings.LARA_MODEL_API_KEY:
                headers["Authorization"] = "Bearer " + settings.LARA_MODEL_API_KEY
            response = httpx.get(
                settings.LARA_MODEL_BASE_URL.rstrip("/") + "/api/tags",
                timeout=2,
                headers=headers,
                trust_env=False,
            )
            response.raise_for_status()
            names = {m["name"] for m in response.json()["models"]}
            found = settings.LARA_MODEL in names or f"{settings.LARA_MODEL}:latest" in names
            state.update(status="available" if found else "model_missing")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            state.update(status="unreachable")
    return state
