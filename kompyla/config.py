from __future__ import annotations

import os
import stat
import warnings
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_env_loaded = False


def load_env_once() -> None:
    """Load the project's `.env` into the process environment exactly once.

    Call this at each process entry point (CLI, Streamlit UI). Afterwards every
    module reads only `os.environ`; the `.env` file is touched here and nowhere
    else in the codebase. Security choices:

    - Explicit `cwd/.env` path — python-dotenv's default walks parent directories
      to the filesystem root, which can silently pick up a `.env` from an ancestor
      (or attacker-controlled) directory. Pinning to the working directory removes
      that ambiguity, and the per-call filesystem scan.
    - `override=False` — real environment variables (Docker secrets, CI, the host
      shell) always win over the file. `.env` is a local-dev convenience, never a
      way to override injected production secrets.
    - A group/other-readable `.env` holding API keys is flagged once so the
      operator can tighten permissions (`chmod 600 .env`).
    """
    global _env_loaded
    if _env_loaded:
        return
    _env_loaded = True

    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        return

    if os.name == "posix" and env_path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        warnings.warn(
            f"{env_path} is readable by group/other but contains secrets. "
            "Restrict it with `chmod 600 .env`.",
            UserWarning,
            stacklevel=2,
        )

    load_dotenv(env_path, override=False)


class LLMConfig(BaseModel):
    provider: str = "ollama"  # "ollama", "anthropic", "openai", "gemini", or "groq"
    model: str = "llama3.2"
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None


class RetrievalConfig(BaseModel):
    enabled_sources: list[str] = Field(
        default_factory=lambda: ["web", "arxiv", "github", "rss"]
    )
    max_per_source: int = 5
    min_relevance: float = 0.5
    use_relevance_filter: bool = True

    # Per-source settings — web search (first key present wins; DDG fallback if none)
    serper_api_key: str | None = None
    brave_api_key: str | None = None
    exa_api_key: str | None = None
    serpapi_api_key: str | None = None
    github_token: str | None = None
    rss_feeds: list[str] = Field(default_factory=list)
    youtube_languages: list[str] = Field(default_factory=lambda: ["en"])


class _EnvOverrides(BaseSettings):
    """Declarative view of the env vars that override `config.yaml`.

    Field names double as the (case-insensitive) environment variable names,
    so pydantic-settings binds them with no manual `os.getenv()` calls and
    coerces `SecretStr` fields automatically. Reads only `os.environ` — `.env`
    is loaded into it separately by `load_env_once()` before this is
    instantiated, so no `env_file` is configured here.
    """

    model_config = SettingsConfigDict(extra="ignore")

    kompyla_llm_provider: str | None = None
    kompyla_llm_model: str | None = None
    ollama_base_url: str | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    serper_api_key: str | None = None
    brave_api_key: str | None = None
    exa_api_key: str | None = None
    serpapi_api_key: str | None = None
    github_token: str | None = None


class KompylaConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)

    @classmethod
    def load(cls, path: Path | None = None) -> KompylaConfig:
        # Reads only os.environ (via _EnvOverrides). `.env` is loaded once at
        # process startup via load_env_once(); this method never touches the
        # file itself.
        config_path = path or Path.home() / ".kompyla" / "config.yaml"
        data: dict = {}
        if config_path.exists():
            data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

        # Env vars take precedence over config file
        env = _EnvOverrides()
        llm_data = data.setdefault("llm", {})
        if env.kompyla_llm_provider:
            llm_data["provider"] = env.kompyla_llm_provider
        if env.kompyla_llm_model:
            llm_data["model"] = env.kompyla_llm_model
        if env.anthropic_api_key:
            llm_data["anthropic_api_key"] = env.anthropic_api_key
        if env.openai_api_key:
            llm_data["openai_api_key"] = env.openai_api_key
        if env.gemini_api_key:
            llm_data["gemini_api_key"] = env.gemini_api_key
        if env.groq_api_key:
            llm_data["groq_api_key"] = env.groq_api_key
        if env.ollama_base_url:
            llm_data["ollama_base_url"] = env.ollama_base_url

        # Auto-detect provider from API keys when not explicitly set
        if not llm_data.get("provider"):
            if llm_data.get("anthropic_api_key"):
                llm_data["provider"] = "anthropic"
            elif llm_data.get("openai_api_key"):
                llm_data["provider"] = "openai"
            elif llm_data.get("gemini_api_key"):
                llm_data["provider"] = "gemini"
            elif llm_data.get("groq_api_key"):
                llm_data["provider"] = "groq"

        retr_data = data.setdefault("retrieval", {})
        if env.serper_api_key:
            retr_data["serper_api_key"] = env.serper_api_key
        if env.brave_api_key:
            retr_data["brave_api_key"] = env.brave_api_key
        if env.exa_api_key:
            retr_data["exa_api_key"] = env.exa_api_key
        if env.serpapi_api_key:
            retr_data["serpapi_api_key"] = env.serpapi_api_key
        if env.github_token:
            retr_data["github_token"] = env.github_token

        return cls(**data)
