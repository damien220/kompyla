"""Tests for the Kompyla Agent Skill script (skills/kompyla-research).

No network, no LLM: the skill's script never calls one. Follows the tmp_path KB
pattern from test_smoke.py.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from kompyla.compiler.ingest import ingest_raw
from kompyla.evolver.gaps import detect_broken_link_gaps
from kompyla.query.qa import select_relevant_pages
from kompyla.schema.models import (
    DomainSchema,
    EntityCategory,
    PageType,
    RelationshipType,
)
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout

_SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "kompyla-research"
    / "scripts"
    / "kompyla_skill.py"
)


def _load_skill_module():
    spec = importlib.util.spec_from_file_location("kompyla_skill", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


skill = _load_skill_module()


_PAGE_JSON = {
    "title": "Python Packaging",
    "page_type": "article",
    "confidence": 0.9,
    "tags": ["packaging", "pypi"],
    "summary": "Python packaging allows distributing reusable code via PyPI.",
    "sections": {
        "Overview": "Packages ship as source distributions or wheels.",
        "Tools": "Use `pip` to install and `twine` to publish.",
    },
    "related_topics": ["pip", "Virtual Environments"],
}


def _schema() -> DomainSchema:
    return DomainSchema(
        domain="Python",
        description="Python programming language",
        page_types=[PageType(name="article", description="General article")],
        entity_categories=[
            EntityCategory(name="concept", description="A concept", examples=[])
        ],
        relationship_types=[
            RelationshipType(
                name="related",
                from_type="article",
                to_type="article",
                description="Related to",
            )
        ],
        seed_queries=["What is Python packaging?"],
    )


@pytest.fixture
def kb(tmp_path):
    """A KB with one uncompiled raw document, as `kompyla init` would leave it."""
    layout = KBLayout(tmp_path)
    layout.create()
    (layout.raw / "intro.md").write_text(
        "# Python Packaging\nPackaging makes Python code shareable.",
        encoding="utf-8",
    )
    layout.schema_file.write_text(
        yaml.dump(_schema().model_dump(), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return layout


def _args(**kwargs) -> argparse.Namespace:
    return argparse.Namespace(**kwargs)


# --- KB loading -------------------------------------------------------------


def test_open_kb_rejects_non_kb(tmp_path):
    with pytest.raises(skill.SkillError):
        skill.open_kb(tmp_path)
    with pytest.raises(skill.SkillError):
        skill.open_kb(tmp_path / "does-not-exist")


def test_script_imports_no_llm_module():
    """The thin-wrapper invariant: the skill must not import kompyla.llm."""
    import ast

    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    assert imported, "expected the script to import something"
    assert not [m for m in imported if m.startswith("kompyla.llm")], imported
    source = _SCRIPT.read_text(encoding="utf-8")
    assert "LLMProvider" not in source
    assert "get_provider" not in source


# --- pending ----------------------------------------------------------------


def test_pending_lists_uncompiled_raw_doc(kb):
    out = skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    assert out["pending"] == 1
    doc = out["documents"][0]
    assert doc["relative_path"] == "raw/intro.md"
    assert "Packaging makes Python code shareable" in doc["content"]
    assert doc["truncated"] is False


def test_pending_empty_after_write_page(kb):
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    raw = kb.raw / "intro.md"
    _write_page(kb, raw, _PAGE_JSON)
    out = skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    assert out["pending"] == 0


# --- write-page -------------------------------------------------------------


def _write_page(layout: KBLayout, raw: Path, data: dict, monkeypatch=None) -> dict:
    """Call cmd_write_page with *data* fed through stdin."""
    import io

    stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(data))
    try:
        return skill.cmd_write_page(_args(kb=layout.root, raw=str(raw)))
    finally:
        sys.stdin = stdin


def test_write_page_matches_compile_document_output(kb, tmp_path):
    """A page written via the skill is byte-identical to compile_document's."""
    from unittest.mock import MagicMock

    from kompyla.compiler.compile import compile_document

    # Reference KB: same inputs, compiled through the standalone LLM path.
    ref_root = tmp_path / "reference"
    ref = KBLayout(ref_root)
    ref.create()
    (ref.raw / "intro.md").write_text(
        (kb.raw / "intro.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    ref_index = MetaIndex(ref.meta_db, ref.root)
    ingest_raw(ref, ref_index)
    llm = MagicMock()
    llm.chat.return_value = json.dumps(_PAGE_JSON)
    ref_page = compile_document(
        ref.raw / "intro.md", ref, _schema(), llm, ref_index
    )
    ref_index.close()

    result = _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)
    skill_page = Path(result["wiki_path"])

    assert skill_page.name == ref_page.name
    assert skill_page.read_text(encoding="utf-8") == ref_page.read_text(
        encoding="utf-8"
    )
    assert result["merged_into_existing"] is False

    # ... and the index bookkeeping matches too
    index = MetaIndex(kb.meta_db, kb.root)
    pages = index.all_pages()
    assert len(pages) == 1
    assert pages[0]["title"] == "Python Packaging"
    assert pages[0]["page_type"] == "article"
    assert pages[0]["confidence"] == pytest.approx(0.9)
    assert json.loads(pages[0]["sources"]) == ["raw/intro.md"]
    assert index.pending_raw_docs() == []
    index.close()
    assert kb.index_file.exists()  # master index rebuilt


def test_write_page_merges_sources_on_second_write(kb):
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    second = kb.raw / "more.md"
    second.write_text("# More\nWheels are zip archives.", encoding="utf-8")
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))

    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)
    result = _write_page(kb, second, _PAGE_JSON)
    assert result["merged_into_existing"] is True

    index = MetaIndex(kb.meta_db, kb.root)
    sources = json.loads(index.all_pages()[0]["sources"])
    index.close()
    assert sources == ["raw/intro.md", "raw/more.md"]


def test_write_page_rejects_bad_payload(kb):
    import io

    stdin = sys.stdin
    sys.stdin = io.StringIO('{"title": "No summary"}')
    try:
        with pytest.raises(skill.SkillError):
            skill.cmd_write_page(_args(kb=kb.root, raw=str(kb.raw / "intro.md")))
    finally:
        sys.stdin = stdin


# --- existing-page ----------------------------------------------------------


def test_existing_page_null_then_populated(kb):
    before = skill.cmd_existing_page(_args(kb=kb.root, title="Python Packaging"))
    assert before["existing"] is None

    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)

    after = skill.cmd_existing_page(_args(kb=kb.root, title="Python Packaging"))
    assert after["existing"] is not None
    assert after["existing"]["metadata"]["title"] == "Python Packaging"
    assert "Summary" in after["existing"]["content"]


# --- gaps -------------------------------------------------------------------


def test_gaps_matches_detect_broken_link_gaps(kb):
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)

    out = skill.cmd_gaps(_args(kb=kb.root))
    index = MetaIndex(kb.meta_db, kb.root)
    expected = detect_broken_link_gaps(kb, index.all_pages())
    index.close()

    assert out["broken_link_queries"] == expected
    assert "pip" in out["broken_link_queries"]
    ctx = out["topic_gap_context"]
    assert ctx["domain"] == "Python"
    assert ctx["page_types"] == ["article"]
    assert ctx["existing_titles"] == ["Python Packaging"]


# --- ask-context ------------------------------------------------------------


def test_ask_context_matches_select_relevant_pages(kb):
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)

    question = "What is Python packaging?"
    out = skill.cmd_ask_context(_args(kb=kb.root, question=question))
    index = MetaIndex(kb.meta_db, kb.root)
    expected = select_relevant_pages(question, index.all_pages())
    index.close()

    assert out["empty_kb"] is False
    assert [p["title"] for p in out["pages"]] == [p["title"] for p in expected]
    assert "---" not in out["pages"][0]["excerpt"]  # frontmatter stripped


def test_ask_context_on_empty_kb(kb):
    out = skill.cmd_ask_context(_args(kb=kb.root, question="anything?"))
    assert out["empty_kb"] is True
    assert out["pages"] == []


# --- save-answer ------------------------------------------------------------


def test_save_answer_writes_synthesis_page(kb):
    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)

    out = skill.cmd_save_answer(
        _args(
            kb=kb.root,
            question="What is Python packaging?",
            answer="It ships code via PyPI. [[Python Packaging]]",
            sources=["Python Packaging", "Nonexistent Page"],
        )
    )
    assert out["sources"] == ["Python Packaging"]
    assert out["unknown_sources"] == ["Nonexistent Page"]
    saved = Path(out["wiki_path"])
    assert saved.exists()
    text = saved.read_text(encoding="utf-8")
    assert "type: synthesis" in text
    assert "query-feedback" in text


# --- lint -------------------------------------------------------------------


def test_lint_on_empty_and_populated_kb(kb):
    empty = skill.cmd_lint(_args(kb=kb.root))
    assert empty["pages"] == 0
    assert empty["broken_links"] == []
    assert Path(empty["report_path"]).exists()

    skill.cmd_pending(_args(kb=kb.root, limit=0, max_chars=8000))
    _write_page(kb, kb.raw / "intro.md", _PAGE_JSON)

    full = skill.cmd_lint(_args(kb=kb.root))
    assert full["pages"] == 1
    assert {b["target"] for b in full["broken_links"]} == {"pip", "Virtual Environments"}
    assert full["orphan_pages"] == ["Python Packaging"]


# --- subprocess wiring ------------------------------------------------------


def test_cli_subprocess_end_to_end(kb):
    """Exercise argparse/stdin wiring the way an agent host would."""
    run = subprocess.run(  # noqa: S603
        [sys.executable, str(_SCRIPT), "pending", "--kb", str(kb.root)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(run.stdout)["pending"] == 1

    written = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(_SCRIPT),
            "write-page",
            "--kb",
            str(kb.root),
            "--raw",
            str(kb.raw / "intro.md"),
        ],
        input=json.dumps(_PAGE_JSON),
        capture_output=True,
        text=True,
        check=True,
    )
    assert Path(json.loads(written.stdout)["wiki_path"]).exists()

    failed = subprocess.run(  # noqa: S603
        [sys.executable, str(_SCRIPT), "lint", "--kb", str(kb.root / "nope")],
        capture_output=True,
        text=True,
    )
    assert failed.returncode == 1
    assert "error:" in failed.stderr
