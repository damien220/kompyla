from __future__ import annotations

import re


def strip_frontmatter(text: str) -> str:
    """Return the markdown body, dropping a leading `--- ... ---` YAML block."""
    if not text.startswith("---"):
        return text
    parts = text.split("---", 2)
    return parts[2].lstrip() if len(parts) >= 3 else text


def slugify(text: str, limit: int = 60, default: str = "untitled") -> str:
    """Filesystem-safe slug: non-alphanumerics → `_`, lowercased, length-capped.

    Returns `default` if the input reduces to an empty string.
    """
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return s[:limit].strip("_") or default
