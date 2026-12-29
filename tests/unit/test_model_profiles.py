import json

import httpx
import pytest

from backend.app.adapters.models import ChatAdapter, ModelError, RulesAdapter, usage
from backend.app.core.config import Settings


@pytest.mark.parametrize(
    ("provider", "suffix", "reply"),
    [
        (
            "ollama",
            "/api/chat",
            {"message": {"content": '{"accepted":true}'}, "prompt_eval_count": 14, "eval_count": 4},
        ),
        (
            "openai",
            "/v1/chat/completions",
            {
                "choices": [{"message": {"content": '{"accepted":true}'}}],
                "usage": {"prompt_tokens": 14, "completion_tokens": 4},
            },
        ),
        (
            "gemini",
            "/v1beta/openai/chat/completions",
            {
                "choices": [{"message": {"content": '{"accepted":true}'}}],
                "usage": {"prompt_tokens": 14, "completion_tokens": 4},
            },
        ),
        (
            "anthropic",
            "/v1/messages",
            {
                "content": [{"type": "text", "text": '{"accepted":true}'}],
                "usage": {"input_tokens": 14, "output_tokens": 4},
            },
        ),
    ],
)
async def test_adapter_contracts_with_local_transport(provider, suffix, reply, monkeypatch):
    profile = Settings(
        _env_file=None,
        LARA_MODEL_PROVIDER=provider,
        LARA_MODEL_BASE_URL=None,
        LARA_MODEL_FORMAT="json_schema",
        LARA_MODEL="example",
        LARA_MODEL_API_KEY=None if provider == "ollama" else "synthetic-example",
    )

    def respond(request):
        assert request.url.path.endswith(suffix)
        body = json.loads(request.content)
        assert "synthetic-example" not in str(body)
        assert body["model"] == "example" and body["stream"] is False
        if provider == "anthropic":
            assert "x-api-key" in request.headers and "authorization" not in request.headers
        elif provider != "ollama":
            assert request.headers["authorization"] == "Bearer synthetic-example"
            assert body["response_format"]["type"] == "json_schema"
        else:
            assert "authorization" not in request.headers
        return httpx.Response(200, json=reply)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    result = await ChatAdapter(profile).generate_structured("policy", "request", {"type": "object"})
    assert result == {"accepted": True}
    assert usage.get() == {"input_tokens": 14, "output_tokens": 4}


async def test_rules_are_not_a_silent_llm_fallback():
    with pytest.raises(ModelError) as error:
        await RulesAdapter().generate_structured("policy", "request")
    assert error.value.code == "INFERENCE_DISABLED"


def test_explicit_portable_drivers_override_legacy_cloud_flags():
    profile = Settings(
        _env_file=None,
        LARA_USE_LIVE_VERTEX_AI=True,
        LARA_USE_LIVE_FIRESTORE=True,
        LARA_MODEL_PROVIDER="rules",
        LARA_MODEL_BASE_URL="http://previous.example",
        LARA_MODEL_API_KEY="unused-key",
        LARA_REPOSITORY="sqlite",
        GOOGLE_CLOUD_PROJECT=None,
    )
    assert profile.LARA_REPOSITORY == "sqlite"
    assert profile.LARA_MODEL_PROVIDER == "rules"
    assert profile.LARA_MODEL_API_KEY is None
    assert profile.LARA_MODEL_BASE_URL is None


def test_driver_check_names_the_mixed_install_without_exposing_credentials(monkeypatch):
    from importlib import metadata

    def missing(package):
        raise metadata.PackageNotFoundError(package)

    profile = Settings(
        _env_file=None,
        LARA_MODEL_PROVIDER="vertex",
        LARA_MODEL="example",
        GOOGLE_CLOUD_PROJECT="example",
        LARA_REPOSITORY="postgres",
        DATABASE_URL="postgresql://private.example/database",
    )
    monkeypatch.setattr(metadata, "version", missing)
    with pytest.raises(RuntimeError) as error:
        profile.require_drivers()
    assert "--adapters all" in str(error.value)
    assert "private.example" not in str(error.value)


def test_compatible_server_accepts_custom_prefix_without_a_key():
    profile = Settings(
        _env_file=None,
        LARA_MODEL_PROVIDER="openai",
        LARA_MODEL_BASE_URL="http://localhost:1234/v1/",
        LARA_MODEL="local",
        LARA_MODEL_API_KEY=None,
        LARA_MODEL_FORMAT="json_object",
    )
    path, headers, body = ChatAdapter(profile).request("system", "message", {"type": "object"})
    assert path == "/chat/completions"
    assert body["response_format"] == {"type": "json_object"} and "Authorization" not in headers
