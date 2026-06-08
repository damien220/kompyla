"""End-to-end smoke test: ingest → compile → rebuild index → answer question.

Uses a mock LLM and a temp-dir KB so no network or API key is needed.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from kompyla.compiler.compile import compile_document
from kompyla.compiler.ingest import ingest_raw
from kompyla.compiler.linker import rebuild_master_index
from kompyla.llm.base import LLMProvider, Message
from kompyla.query.qa import answer_question
from kompyla.schema.models import DomainSchema, EntityCategory, PageType, RelationshipType
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


_COMPILE_RESPONSE = json.dumps({
    "title": "Python Packaging",
    "page_type": "article",
    "confidence": 0.9,
    "tags": ["packaging", "pypi"],
    "summary": "Python packaging allows distributing reusable code via PyPI.",
    "sections": {
        "Overview": "Packages are distributed as source distributions or wheels.",
        "Tools": "Use `pip` to install and `twine` to publish.",
    },
    "related_topics": ["pip", "virtual environments"],
})

_QA_RESPONSE = "Python packaging distributes code via PyPI. [[Python Packaging]]"


class _MockLLM(LLMProvider):
    """Returns compile JSON on the first call, then a plain-text QA answer."""

    def __init__(self):
        self._calls = 0

    @property
    def model_name(self) -> str:
        return "mock"

    def chat(self, messages: list[Message], system: str = "", json_mode: bool = False) -> str:
        self._calls += 1
        if json_mode:
            return _COMPILE_RESPONSE
        return _QA_RESPONSE


@pytest.fixture
def kb(tmp_path):
    layout = KBLayout(tmp_path)
    layout.create()
    (layout.raw / "intro.md").write_text(
        "# Python Packaging\nPackaging makes Python code shareable.",
        encoding="utf-8",
    )
    schema = DomainSchema(
        domain="Python",
        description="Python programming language",
        page_types=[PageType(name="article", description="General article")],
        entity_categories=[EntityCategory(name="concept", description="A concept", examples=[])],
        relationship_types=[
            RelationshipType(name="related", from_type="article", to_type="article", description="Related to")
        ],
        seed_queries=["What is Python packaging?"],
    )
    return layout, schema


def test_full_pipeline(kb):
    layout, schema = kb
    llm = _MockLLM()
    index = MetaIndex(layout.meta_db, layout.root)

    # ingest
    found = ingest_raw(layout, index)
    assert len(found) == 1

    # compile
    pending = index.pending_raw_docs()
    assert len(pending) == 1
    raw_path = Path(pending[0]["path"])
    wiki_path = compile_document(raw_path, layout, schema, llm, index)
    assert wiki_path is not None
    assert wiki_path.exists()

    # rebuild master index
    rebuild_master_index(layout, index)
    assert layout.index_file.exists()

    # all pending should now be compiled
    assert index.pending_raw_docs() == []

    # answer_question returns non-empty answer
    answer, _ = answer_question("What is Python packaging?", layout, index, schema, llm)
    assert answer.strip()

    # wiki_path stored in DB is absolute and points to an existing file
    pages = index.all_pages()
    assert len(pages) == 1
    stored = Path(pages[0]["wiki_path"])
    assert stored.is_absolute()
    assert stored.exists()

    index.close()


def test_path_portability(kb):
    """Paths stored in the DB are relative; moving the KB root must not break reads."""
    layout, schema = kb
    llm = _MockLLM()
    index = MetaIndex(layout.meta_db, layout.root)

    ingest_raw(layout, index)
    raw_path = Path(index.pending_raw_docs()[0]["path"])
    compile_document(raw_path, layout, schema, llm, index)
    index.close()

    # Verify raw DB storage is relative (not absolute)
    import sqlite3
    conn = sqlite3.connect(layout.meta_db)
    row = conn.execute("SELECT path FROM raw_docs LIMIT 1").fetchone()
    conn.close()
    assert not Path(row[0]).is_absolute(), f"Expected relative path, got: {row[0]}"

    wiki_row = sqlite3.connect(layout.meta_db)
    wrow = wiki_row.execute("SELECT wiki_path FROM pages LIMIT 1").fetchone()
    wiki_row.close()
    assert not Path(wrow[0]).is_absolute(), f"Expected relative wiki_path, got: {wrow[0]}"
