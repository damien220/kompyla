from __future__ import annotations

from .base import LLMProvider, Message


class GroqProvider(LLMProvider):
    def __init__(
        self, model: str = "llama-3.3-70b-versatile", api_key: str | None = None
    ):
        try:
            from groq import Groq
        except ImportError as exc:
            raise ImportError(
                "The 'groq' package is required for the Groq provider. "
                "Install it with: pip install groq"
            ) from exc
        self._model = model
        self._client = Groq(api_key=api_key, timeout=120.0)

    @property
    def model_name(self) -> str:
        return self._model

    def chat(
        self,
        messages: list[Message],
        system: str = "",
        json_mode: bool = False,
    ) -> str:
        msgs: list[dict] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend({"role": m.role, "content": m.content} for m in messages)
        kwargs: dict = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self._client.chat.completions.create(
            model=self._model,
            messages=msgs,  # type: ignore[arg-type]
            max_tokens=8192,
            **kwargs,
        )
        return response.choices[0].message.content or ""
