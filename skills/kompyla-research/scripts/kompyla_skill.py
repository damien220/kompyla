#!/usr/bin/env python3
"""Deterministic half of the Kompyla Agent Skill.

Every subcommand here does file I/O, SQLite bookkeeping, dedup, keyword ranking
or link analysis — never LLM judgement. The reasoning steps (compiling a raw
document into page JSON, merging pages, suggesting topic gaps, answering a
question) are performed by the agent host that invokes this script, so the
skill needs no LLM API key of its own.

Nothing in this file imports ``kompyla.llm`` — that is the invariant that keeps
the skill thin rather than a second copy of the standalone app.

All subcommands print JSON to stdout on success and a plain-text error to
stderr with a non-zero exit code on failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

from kompyla.compiler.compile import (
    _MAX_SOURCE_CHARS,
    finalize_compiled_page,
    load_existing_page,
)
from kompyla.compiler.ingest import ingest_raw
from kompyla.compiler.linker import rebuild_master_index
from kompyla.config import KompylaConfig, load_env_once
from kompyla.evolver.gaps import detect_broken_link_gaps
from kompyla.evolver.lint import (
    find_broken_links,
    find_low_confidence_pages,
    find_orphan_pages,
    find_stale_pages,
    lint_kb,
)
from kompyla.query.qa import save_answer_page, select_relevant_pages
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout
from kompyla.utils.prompt_utils import sanitize_external_content
from kompyla.utils.text_utils import slugify, strip_frontmatter

# Matches query/qa.py's own per-page excerpt budget.
_PER_PAGE_CHARS = 2_000


class SkillError(Exception):
    """A user-facing error: printed to stderr, exits non-zero."""


# ---------------------------------------------------------------------------
# KB loading
# ---------------------------------------------------------------------------


def open_kb(kb_path: Path) -> tuple[KBLayout, MetaIndex, DomainSchema]:
    """Open an *existing* Kompyla KB. This skill never creates one."""
    root = Path(kb_path).expanduser()
    if not root.is_dir():
        raise SkillError(f"KB path does not exist or is not a directory: {root}")
    layout = KBLayout(root)
    if not layout.schema_file.exists():
        raise SkillError(
            f"{root} is not a Kompyla knowledge base (no index/schema.yaml). "
            "Create one first with the standalone CLI: "
            f"kompyla init '<domain>' --path {root}"
        )
    schema = DomainSchema(
        **yaml.safe_load(layout.schema_file.read_text(encoding="utf-8"))
    )
    index = MetaIndex(layout.meta_db, layout.root)
    return layout, index, schema


def _schema_context(schema: DomainSchema) -> dict[str, Any]:
    return {
        "domain": schema.domain,
        "description": schema.description,
        "page_types": [pt.name for pt in schema.page_types],
        "entity_categories": [ec.name for ec in schema.entity_categories],
    }


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def cmd_retrieve(args: argparse.Namespace) -> dict[str, Any]:
    """Fetch sources for one or more queries, dedup them, save into raw/.

    No LLM relevance filter runs here (the standalone CLI's filter is an LLM
    call); this is equivalent to ``kompyla search --no-filter``.
    """
    from kompyla.filter.dedup import Deduplicator
    from kompyla.retriever import (
        ArxivConnector,
        GitHubConnector,
        RSSConnector,
        WebSearchConnector,
        YouTubeConnector,
    )
    from kompyla.retriever.base import SourceConnector
    from kompyla.retriever.orchestrator import RetrievalOrchestrator

    layout, index, schema = open_kb(args.kb)
    load_env_once()
    cfg = KompylaConfig.load()
    rcfg = cfg.retrieval

    # Mirrors cli.py's _build_connectors().
    available: dict[str, SourceConnector] = {
        "web": WebSearchConnector(
            serper_api_key=rcfg.serper_api_key,
            brave_api_key=rcfg.brave_api_key,
            exa_api_key=rcfg.exa_api_key,
            serpapi_api_key=rcfg.serpapi_api_key,
        ),
        "arxiv": ArxivConnector(),
        "github": GitHubConnector(token=rcfg.github_token),
        "rss": RSSConnector(feeds=rcfg.rss_feeds),
        "youtube": YouTubeConnector(languages=rcfg.youtube_languages),
    }
    only = [s.strip() for s in args.sources.split(",")] if args.sources else None
    requested = only or rcfg.enabled_sources
    connectors = [available[name] for name in requested if name in available]
    if not connectors:
        index.close()
        raise SkillError(
            "No source connectors enabled or available. Configure retrieval in "
            "~/.kompyla/config.yaml (enabled_sources) or pass --sources."
        )

    orchestrator = RetrievalOrchestrator(
        connectors=connectors,
        layout=layout,
        index=index,
        relevance_scorer=None,
        deduplicator=Deduplicator(),
        max_per_source=args.max or rcfg.max_per_source,
    )
    queries = list(args.query) or list(schema.seed_queries)
    summary = orchestrator.search(queries, schema=schema)
    index.close()

    return {
        "queries": queries,
        "enabled_sources": orchestrator.enabled_sources(),
        "relevance_filter": "off (no LLM used by the skill)",
        "fetched": summary["fetched"],
        "after_dedup": summary["after_dedup"],
        "accepted": summary["accepted"],
        "saved": summary["saved"],
        "saved_paths": [str(p) for p in summary["saved_paths"]],
    }


def cmd_pending(args: argparse.Namespace) -> dict[str, Any]:
    """Register anything new in raw/ and return uncompiled docs with content."""
    layout, index, _schema = open_kb(args.kb)
    ingest_raw(layout, index)
    docs: list[dict[str, Any]] = []
    for row in index.pending_raw_docs():
        try:
            path = layout.validate_kb_path(Path(row["path"]))
        except ValueError:
            continue
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        docs.append(
            {
                "path": str(path),
                "relative_path": str(path.relative_to(layout.root)),
                "title": row["title"],
                "url": row["url"],
                "source_type": row["source_type"],
                "truncated": len(text) > args.max_chars,
                "content": sanitize_external_content(text[: args.max_chars]),
            }
        )
        if args.limit and len(docs) >= args.limit:
            break
    index.close()
    return {"pending": len(docs), "documents": docs}


def cmd_existing_page(args: argparse.Namespace) -> dict[str, Any]:
    """Return the current page for *title*, or null — merge context for compile."""
    layout, index, _schema = open_kb(args.kb)
    index.close()
    wiki_path = layout.wiki / f"{slugify(args.title)}.md"
    existing = load_existing_page(wiki_path)
    if existing is None:
        return {"title": args.title, "wiki_path": str(wiki_path), "existing": None}
    return {
        "title": args.title,
        "wiki_path": str(wiki_path),
        "existing": {
            "metadata": json.loads(json.dumps(existing["metadata"], default=str)),
            "content": sanitize_external_content(
                existing["content"][:_MAX_SOURCE_CHARS]
            ),
        },
    }


def cmd_write_page(args: argparse.Namespace) -> dict[str, Any]:
    """Write page JSON (from stdin) to wiki/ and update the index."""
    layout, index, _schema = open_kb(args.kb)
    try:
        payload = sys.stdin.read()
        if not payload.strip():
            raise SkillError("No JSON received on stdin.")
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise SkillError(f"stdin is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise SkillError("Expected a JSON object with title/summary/sections.")
        for field in ("title", "summary"):
            if not data.get(field):
                raise SkillError(f"Page JSON is missing required field {field!r}.")

        try:
            raw_path = layout.validate_kb_path(Path(args.raw))
        except ValueError as exc:
            raise SkillError(str(exc)) from exc
        if not raw_path.exists():
            raise SkillError(f"Raw document not found: {raw_path}")

        wiki_path = layout.wiki / f"{slugify(data['title'])}.md"
        existing = load_existing_page(wiki_path)
        written = finalize_compiled_page(raw_path, data, layout, index, existing)
        rebuild_master_index(layout, index)
    finally:
        index.close()

    return {
        "wiki_path": str(written),
        "title": data["title"],
        "merged_into_existing": existing is not None,
        "raw_marked_compiled": str(raw_path),
    }


def cmd_lint(args: argparse.Namespace) -> dict[str, Any]:
    """Fully deterministic health check — no host-model reasoning needed."""
    layout, index, _schema = open_kb(args.kb)
    pages = index.all_pages()
    report = lint_kb(layout, index)
    result: dict[str, Any] = {
        "pages": len(pages),
        "report_path": str(report),
        "broken_links": [
            {"page": src, "target": target}
            for src, target in find_broken_links(layout, pages)
        ],
        "low_confidence_pages": [
            {"title": p["title"], "confidence": p["confidence"]}
            for p in find_low_confidence_pages(pages)
        ],
        "stale_pages": [
            {"title": p["title"], "updated_at": p["updated_at"]}
            for p in find_stale_pages(pages)
        ],
        "orphan_pages": [p["title"] for p in find_orphan_pages(layout, pages)],
    }
    index.close()
    return result


def cmd_gaps(args: argparse.Namespace) -> dict[str, Any]:
    """Deterministic broken-link gaps + the context for host-side topic gaps."""
    layout, index, schema = open_kb(args.kb)
    pages = index.all_pages()
    result = {
        "broken_link_queries": detect_broken_link_gaps(layout, pages),
        "topic_gap_context": {
            **_schema_context(schema),
            "page_count": len(pages),
            "existing_titles": [
                sanitize_external_content(p["title"]) for p in pages[:80]
            ],
        },
        "topic_gap_instructions": (
            "Produce 3-8 missing topics yourself from topic_gap_context — each "
            'specific and phrased as a searchable query — as {"missing_topics": '
            '["...", "..."]}. This script performs no LLM call.'
        ),
    }
    index.close()
    return result


def cmd_ask_context(args: argparse.Namespace) -> dict[str, Any]:
    """Rank pages by keyword overlap and return the same excerpts qa.py uses."""
    layout, index, _schema = open_kb(args.kb)
    pages = index.all_pages()
    if not pages:
        index.close()
        return {"question": args.question, "pages": [], "empty_kb": True}

    selected = select_relevant_pages(args.question, pages)
    blocks: list[dict[str, Any]] = []
    for p in selected:
        try:
            wpath = layout.validate_kb_path(Path(p["wiki_path"]))
        except ValueError:
            continue
        if not wpath.exists():
            continue
        text = sanitize_external_content(
            strip_frontmatter(wpath.read_text(encoding="utf-8"))
        )
        blocks.append(
            {
                "title": p["title"],
                "wiki_path": str(wpath),
                "confidence": p["confidence"],
                "excerpt": text[:_PER_PAGE_CHARS],
            }
        )
    index.close()
    return {"question": args.question, "empty_kb": False, "pages": blocks}


def cmd_save_answer(args: argparse.Namespace) -> dict[str, Any]:
    """Persist a host-produced answer as a synthesis page (feedback loop)."""
    layout, index, _schema = open_kb(args.kb)
    try:
        answer = args.answer if args.answer is not None else sys.stdin.read()
        if not answer.strip():
            raise SkillError("No answer text given (use --answer or pipe on stdin).")
        pages = index.all_pages()
        by_title = {p["title"].lower(): p for p in pages}
        sources = []
        unknown = []
        for title in args.sources or []:
            match = by_title.get(title.lower())
            if match is None:
                unknown.append(title)
            else:
                sources.append(match)
        path = save_answer_page(args.question, answer.strip(), sources, layout, index)
        rebuild_master_index(layout, index)
    finally:
        index.close()
    return {
        "wiki_path": str(path),
        "sources": [p["title"] for p in sources],
        "unknown_sources": unknown,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kompyla_skill.py",
        description=(
            "Deterministic Kompyla operations for an agent host. Operates on an "
            "existing KB; never calls an LLM."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.add_argument("--kb", required=True, type=Path, help="KB root directory")
        return p

    p_retrieve = add("retrieve", "Fetch + dedup sources into raw/.")
    p_retrieve.add_argument("query", nargs="*", help="Queries (default: seed_queries)")
    p_retrieve.add_argument("--sources", help="Comma-separated subset, e.g. web,arxiv")
    p_retrieve.add_argument("--max", type=int, default=0, help="Max results per source")
    p_retrieve.set_defaults(func=cmd_retrieve)

    p_pending = add("pending", "List uncompiled raw docs with their text.")
    p_pending.add_argument("--limit", type=int, default=0, help="Max documents")
    p_pending.add_argument(
        "--max-chars",
        type=int,
        default=_MAX_SOURCE_CHARS,
        help="Per-document character budget",
    )
    p_pending.set_defaults(func=cmd_pending)

    p_existing = add("existing-page", "Show the current page for a title, or null.")
    p_existing.add_argument("--title", required=True)
    p_existing.set_defaults(func=cmd_existing_page)

    p_write = add("write-page", "Write page JSON (stdin) into wiki/ and the index.")
    p_write.add_argument("--raw", required=True, help="Raw doc this page compiles")
    p_write.set_defaults(func=cmd_write_page)

    add("lint", "Run the deterministic health check.").set_defaults(func=cmd_lint)
    add("gaps", "Broken-link gaps + topic-gap context.").set_defaults(func=cmd_gaps)

    p_ask = add("ask-context", "Rank pages for a question and return excerpts.")
    p_ask.add_argument("question")
    p_ask.set_defaults(func=cmd_ask_context)

    p_save = add("save-answer", "Save a host-written answer as a synthesis page.")
    p_save.add_argument("--question", required=True)
    p_save.add_argument("--answer", help="Answer text (default: read stdin)")
    p_save.add_argument("--sources", nargs="*", help="Cited page titles")
    p_save.set_defaults(func=cmd_save_answer)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = args.func(args)
    except SkillError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - surface any failure as clean output
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
