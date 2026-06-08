from __future__ import annotations

import streamlit as st

from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout
from kompyla.utils.text_utils import strip_frontmatter
from .browse import _search_corpus


def search(layout: KBLayout, index: MetaIndex) -> None:
    st.header("Search")
    q = st.text_input("Query", "")
    if not q:
        return
    q_lower = q.lower()

    pages_sig = tuple(
        (p["title"], p["wiki_path"], p["confidence"] or 0.0, p["updated_at"] or "")
        for p in index.all_pages()
    )
    corpus = _search_corpus(pages_sig)

    hits = [
        d for d in corpus
        if q_lower in d["title"].lower() or q_lower in d["text_lower"]
    ]
    st.caption(f"{len(hits)} hit(s)")
    for d in hits[:20]:
        with st.expander(f"**{d['title']}** — {d['confidence']:.0%}"):
            text = strip_frontmatter(d["text"])
            idx = text.lower().find(q_lower)
            if idx >= 0:
                start = max(0, idx - 200)
                snippet = text[start:idx + 400]
                st.markdown(f"_{snippet}_")
            st.markdown("---")
            st.markdown(text[:2000])
