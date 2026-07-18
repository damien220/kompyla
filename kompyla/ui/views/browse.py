from __future__ import annotations

from pathlib import Path

import streamlit as st

from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout
from kompyla.utils.text_utils import strip_frontmatter


@st.cache_data(show_spinner=False)
def _search_corpus(pages_sig: tuple) -> list[dict]:
    """Read each wiki page once and cache the result.

    Keyed by `pages_sig` (title, path, confidence, updated_at per page), so the
    files are re-read only when a page is added/changed — not on every keystroke,
    which previously re-read the whole KB from disk on each render.
    """
    corpus: list[dict] = []
    for title, wiki_path, confidence, _updated in pages_sig:
        wpath = Path(wiki_path)
        if not wpath.exists():
            continue
        text = wpath.read_text(encoding="utf-8")
        corpus.append(
            {
                "title": title,
                "confidence": confidence,
                "text": text,
                "text_lower": text.lower(),
            }
        )
    return corpus


def browse(layout: KBLayout, index: MetaIndex) -> None:
    pages = index.all_pages()
    st.header("Browse Wiki")

    types = sorted({(p["page_type"] or "misc") for p in pages})
    selected_type = st.selectbox("Page type", ["all"] + types)
    min_conf = st.slider("Min confidence", 0.0, 1.0, 0.0, 0.05)

    filtered = [
        p
        for p in pages
        if (selected_type == "all" or p["page_type"] == selected_type)
        and (p["confidence"] or 0) >= min_conf
    ]

    st.caption(f"{len(filtered)} of {len(pages)} pages")

    titles = [p["title"] for p in filtered]
    if not titles:
        st.info("No pages match.")
        return
    chosen = st.selectbox("Page", titles)
    page = next(p for p in filtered if p["title"] == chosen)

    wpath = Path(page["wiki_path"])
    if wpath.exists():
        col1, col2, col3 = st.columns(3)
        col1.metric("Confidence", f"{(page['confidence'] or 0):.0%}")
        col2.metric("Type", page["page_type"] or "misc")
        col3.metric("Updated", (page["updated_at"] or "")[:10])
        st.markdown(strip_frontmatter(wpath.read_text(encoding="utf-8")))
