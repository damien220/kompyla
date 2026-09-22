from __future__ import annotations

import importlib

from ..config import LLMConfig
from .base import LLMProvider, Message

SUPPORTED_PROVIDERS = ("ollama", "anthropic", "openai", "gemini", "groq")

# Cloud providers and the LLMConfig field holding their key.
_API_KEY_FIELDS = {
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "gemini": "gemini_api_key",
    "groq": "groq_api_key",
}

# Human-facing env var names, used in guidance messages.
_ENV_VARS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
}


def provider_availability(provider: str, cfg: LLMConfig) -> tuple[bool, str]:
    """Report whether `provider` can be used with the current config.

    Returns ``(available, message)``. Cloud providers require their API key to
    be present; Ollama is always available (it only needs an endpoint). No
    network calls are made — this is a cheap pre-flight check for the CLI and UI.
    """
    provider = provider.lower()
    if provider == "ollama":
        return True, f"Local Ollama at {cfg.ollama_base_url}"
    field = _API_KEY_FIELDS.get(provider)
    if field is None:
        return False, f"Unknown provider '{provider}'."
    if getattr(cfg, field, None):
        return True, f"{provider.capitalize()} API key detected."
    return False, (
        f"{_ENV_VARS[provider]} is not set — add it to your .env or environment "
        f"to use the {provider} provider."
    )


def get_provider(cfg: LLMConfig) -> LLMProvider:
    """Build the configured provider, importing only that provider's SDK.

    Provider SDKs are heavy; importing all five on every CLI invocation adds
    0.5–2 s of startup latency. Each branch imports lazily so only the selected
    provider's dependency is loaded.
    """
    provider = cfg.provider.lower()

    # Fail fast with a clear message instead of a cryptic SDK error mid-pipeline.
    if provider in _API_KEY_FIELDS:
        available, message = provider_availability(provider, cfg)
        if not available:
            raise ValueError(message)

    if provider == "anthropic":
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            model=cfg.model,
            api_key=cfg.anthropic_api_key.get_secret_value()
            if cfg.anthropic_api_key
            else None,
        )
    if provider == "openai":
        from .openai_provider import OpenAIProvider

        return OpenAIProvider(
            model=cfg.model,
            api_key=cfg.openai_api_key.get_secret_value()
            if cfg.openai_api_key
            else None,
        )
    if provider == "gemini":
        from .gemini_provider import GeminiProvider

        return GeminiProvider(
            model=cfg.model,
            api_key=cfg.gemini_api_key.get_secret_value()
            if cfg.gemini_api_key
            else None,
        )
    if provider == "groq":
        from .groq_provider import GroqProvider

        return GroqProvider(
            model=cfg.model,
            api_key=cfg.groq_api_key.get_secret_value() if cfg.groq_api_key else None,
        )

    from .ollama_provider import OllamaProvider

    return OllamaProvider(model=cfg.model, base_url=cfg.ollama_base_url)


# Backward-compatible lazy access to the concrete classes (e.g.
# ``from kompyla.llm import OllamaProvider``) without importing every SDK at
# module load time.
_LAZY_CLASSES = {
    "AnthropicProvider": ".anthropic_provider",
    "OllamaProvider": ".ollama_provider",
    "OpenAIProvider": ".openai_provider",
    "GeminiProvider": ".gemini_provider",
    "GroqProvider": ".groq_provider",
}


def __getattr__(name: str) -> type[LLMProvider]:
    module = _LAZY_CLASSES.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    cls: type[LLMProvider] = getattr(importlib.import_module(module, __name__), name)
    return cls


__all__ = [
    "LLMProvider",
    "Message",
    "AnthropicProvider",
    "OllamaProvider",
    "OpenAIProvider",
    "GeminiProvider",
    "GroqProvider",
    "get_provider",
    "provider_availability",
    "SUPPORTED_PROVIDERS",
]
