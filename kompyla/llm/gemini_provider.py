from __future__ import annotations

from google import genai
from google.genai import types

from .base import LLMProvider, Message


class GeminiProvider(LLMProvider):
    def __init__(self, model: str = "gemini-2.0-flash", api_key: str | None = None):
        self._model = model
        self._client = genai.Client(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model

    def chat(
        self,
        messages: list[Message],
        system: str = "",
        json_mode: bool = False,
    ) -> str:
        contents = []
        for m in messages:
            role = "model" if m.role == "assistant" else "user"
            contents.append(
                types.Content(role=role, parts=[types.Part(text=m.content)])
            )

        cfg_kwargs: dict = {"max_output_tokens": 8192}
        if system:
            cfg_kwargs["system_instruction"] = system
        if json_mode:
            cfg_kwargs["response_mime_type"] = "application/json"
        cfg = types.GenerateContentConfig(**cfg_kwargs)
        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,  # type: ignore[arg-type]
            config=cfg,
        )
        return response.text or ""
