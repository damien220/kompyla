"""Synthetic Q&A training data generator from mature wiki pages."""

from __future__ import annotations

import json
import warnings
from pathlib import Path

from kompyla.llm.base import LLMProvider, Message
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout
from kompyla.utils.json_utils import parse_llm_json
from kompyla.utils.prompt_utils import sanitize_external_content
from kompyla.utils.text_utils import strip_frontmatter

_PROMPT_TMPL = """\
You are a training-data generator.  Given the wiki article below, generate {n} \
question-answer pairs that a student might ask and that the article directly answers.

Rules:
- Each question must be answerable using only the text provided.
- Answers should be concise (1-3 sentences) and use the article's own words where natural.
- Return ONLY a JSON array, no markdown fences.  Format:
  [{{"question": "...", "answer": "..."}}]

Article title: {title}

{body}
"""


def generate_training_data(
    layout: KBLayout,
    index: MetaIndex,
    llm: LLMProvider,
    *,
    min_confidence: float = 0.7,
    pairs_per_page: int = 3,
) -> list[dict]:
    """Generate Q&A pairs from high-confidence wiki pages.

    Each returned dict has keys: prompt, completion, source, confidence.
    """
    pages = [p for p in index.all_pages() if (p["confidence"] or 0) >= min_confidence]
    records: list[dict] = []

    for page in pages:
        wpath = Path(page["wiki_path"])
        if not wpath.exists():
            continue
        body = strip_frontmatter(wpath.read_text(encoding="utf-8")).strip()
        if len(body) < 200:
            continue

        prompt_text = _PROMPT_TMPL.format(
            n=pairs_per_page,
            title=sanitize_external_content(page["title"]),
            body=sanitize_external_content(body[:4000]),
        )
        try:
            raw = llm.chat([Message(role="user", content=prompt_text)])
            pairs = _parse_pairs(raw)
        except Exception as exc:
            warnings.warn(
                f"Synth Q&A generation failed for {page['title']!r}: {exc}",
                UserWarning,
                stacklevel=2,
            )
            continue

        for pair in pairs:
            if not pair.get("question") or not pair.get("answer"):
                continue
            records.append(
                {
                    "prompt": pair["question"].strip(),
                    "completion": pair["answer"].strip(),
                    "source": page["title"],
                    "confidence": page["confidence"],
                }
            )

    return records


def save_training_data(records: list[dict], out_path: Path) -> Path:
    """Write records to a JSONL file (one JSON object per line)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return out_path


def _parse_pairs(text: str) -> list[dict]:
    return parse_llm_json(text, expect_list=True)  # type: ignore[return-value]
