"""Optional Google Cloud adapter. Only this module uses the Vertex SDK."""

import asyncio

from backend.app.adapters.models import BaseModelAdapter, ModelError, parse_object, usage
from backend.app.core.config import settings


class VertexAIGeminiAdapter(BaseModelAdapter):
    def __init__(self, project, location, model_id, client=None):
        if client is None:
            from google import genai

            client = genai.Client(vertexai=True, project=project, location=location)
        self.client = client
        self.model_id = model_id

    async def generate_structured(self, system_prompt, user_prompt, schema=None):
        usage.set(None)
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_json_schema=schema,
            max_output_tokens=settings.LARA_MODEL_MAX_TOKENS,
            http_options=types.HttpOptions(timeout=int(1000 * settings.LARA_MODEL_TIMEOUT_SECONDS)),
        )
        try:
            reply = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_id,
                contents=user_prompt,
                config=config,
            )
            metrics = getattr(reply, "usage_metadata", None)
            if metrics:
                usage.set(
                    {
                        "input_tokens": metrics.prompt_token_count,
                        "output_tokens": metrics.candidates_token_count,
                    }
                )
            return parse_object(reply.text)
        except ModelError:
            raise
        except Exception:
            raise ModelError(
                "Vertex request failed. Check the configured project, model and service identity."
            ) from None
