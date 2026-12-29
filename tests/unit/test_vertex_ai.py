from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.app.adapters.models import ModelError, usage
from backend.app.adapters.vertex_ai import VertexAIGeminiAdapter


@pytest.fixture
def adapter():
    pytest.importorskip("google.genai", reason="Optional Google driver profile")
    client = Mock()
    return VertexAIGeminiAdapter("demo", "global", "example", client=client)


@pytest.mark.parametrize("schema", [None, {"type": "object"}])
async def test_vertex_adapter_valid_structured_output(adapter, schema):
    model = adapter.client.models.generate_content
    model.return_value = SimpleNamespace(
        text='{"answer":42}',
        usage_metadata=SimpleNamespace(prompt_token_count=22, candidates_token_count=6),
    )
    response = await adapter.generate_structured("instruction", "observation", schema)
    assert response == {"answer": 42}
    assert usage.get() == {"input_tokens": 22, "output_tokens": 6}
    assert model.call_args.kwargs["config"].response_mime_type == "application/json"
    assert model.call_args.kwargs["model"] == "example"


@pytest.mark.parametrize("text", ["bad-json", "", "[]", None])
async def test_vertex_adapter_rejects_malformed_response(adapter, text):
    adapter.client.models.generate_content.return_value = SimpleNamespace(text=text)
    with pytest.raises(ModelError) as error:
        await adapter.generate_structured("system", "message")
    assert error.value.code == "INVALID_MODEL_OUTPUT"


async def test_vertex_adapter_sanitizes_provider_errors(adapter):
    adapter.client.models.generate_content.side_effect = ValueError("private diagnostic")
    with pytest.raises(ModelError) as error:
        await adapter.generate_structured("system", "message")
    assert "private diagnostic" not in str(error.value)
