"""Utilities for safely injecting external content into LLM prompts."""

from __future__ import annotations

import re

# Matches structural delimiter lines used to frame external content in prompts:
#   --- BEGIN SOURCE ---  /  --- END SOURCE ---  /  --- BEGIN ---  etc.
# An attacker-controlled document containing such a line could close the
# delimited block early and inject instructions into the LLM context.
_PROMPT_DELIMITER = re.compile(
    r"^[ \t]*-{3,}[ \t]*(?:BEGIN|END)\b[^\n]*$",
    re.MULTILINE | re.IGNORECASE,
)

# Matches role-injection prefixes that some models interpret as conversation
# turn markers: "system:", "user:", "assistant:" at the start of a line.
_ROLE_PREFIX = re.compile(
    r"^(?:system|user|assistant)[ \t]*:",
    re.MULTILINE | re.IGNORECASE,
)


def sanitize_external_content(text: str) -> str:
    """Strip prompt-injection patterns from externally sourced text before
    injecting it into an LLM prompt template.

    Removes:
    - Delimiter lines matching ``--- BEGIN/END <keyword> ---`` that could
      break the surrounding prompt structure.
    - Role-prefix lines (``system:``, ``user:``, ``assistant:``) that some
      models interpret as conversation-turn markers.
    """
    text = _PROMPT_DELIMITER.sub("", text)
    text = _ROLE_PREFIX.sub("", text)
    return text
