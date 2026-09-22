from __future__ import annotations

import re
import urllib.parse
import warnings

import httpx
import ollama

from .base import LLMProvider, Message

_CONNECT_TIMEOUT = 10.0  # seconds to establish the TCP connection
_WRITE_TIMEOUT = 30.0  # seconds to send the request body


def _read_timeout(model_name: str) -> float:
    """Return a read timeout tuned to the model's approximate parameter count.

    For non-streaming Ollama requests the read timeout must cover both the
    cold-start model-load phase (loading weights from disk into RAM/VRAM) and
    the full generation time.  Larger models need more time on both counts.

    The heuristic extracts a param-count token from the model name
    (e.g. ``llama3:7b`` → 7, ``mixtral:8x7b`` → 56, ``phi3:latest`` → default).

    Timeouts (seconds):
        <=  3 B  →  120   (tiny:  1B–3B,  ~2 min)
        <=  9 B  →  300   (small: 7B–8B,  ~5 min)
        <= 20 B  →  600   (medium: 13B–14B, ~10 min)
        <= 60 B  →  900   (large: 30B–56B, ~15 min)
          > 60 B → 1800   (very large: 70B+, ~30 min)
    """
    match = re.search(r"[:\-_v](\d+)x(\d+)b\b", model_name, re.IGNORECASE)
    if match:
        params_b = int(match.group(1)) * int(match.group(2))
    else:
        m2 = re.search(r"[:\-_v](\d+)b\b", model_name, re.IGNORECASE)
        params_b = int(m2.group(1)) if m2 else 7  # default: assume 7B

    if params_b <= 3:
        return 120.0
    if params_b <= 9:
        return 300.0
    if params_b <= 20:
        return 600.0
    if params_b <= 60:
        return 900.0
    return 1800.0


class OllamaProvider(LLMProvider):
    def __init__(
        self, model: str = "llama3.2", base_url: str = "http://localhost:11434"
    ):
        self._model = model
        read_t = _read_timeout(model)
        timeout = httpx.Timeout(
            connect=_CONNECT_TIMEOUT,
            read=read_t,
            write=_WRITE_TIMEOUT,
            pool=_CONNECT_TIMEOUT,
        )
        self._client = ollama.Client(host=base_url, timeout=timeout)
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme == "http" and parsed.hostname not in (
            "localhost",
            "127.0.0.1",
            "::1",
        ):
            warnings.warn(
                f"Ollama endpoint {base_url!r} uses plain HTTP over a non-local address. "
                "Prompts and KB content will be transmitted in cleartext over the network. "
                "Use SSH tunneling or a local Ollama instance for sensitive data.",
                UserWarning,
                stacklevel=2,
            )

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
        try:
            response = self._client.chat(
                model=self._model,
                messages=msgs,
                format="json" if json_mode else None,
            )
        except Exception as exc:
            raise RuntimeError(
                f"Ollama request failed — is Ollama running at {self._client._client.base_url}?\n"
                f"Start it with: ollama serve\n"
                f"Pull the model with: ollama pull {self._model}\n"
                f"Original error: {exc}"
            ) from exc
        return response.message.content or ""
