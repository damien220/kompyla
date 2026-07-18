from __future__ import annotations

import streamlit as st

from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def stats(layout: KBLayout, index: MetaIndex) -> None:
    st.header("Stats")
    pages = index.all_pages()
    raw = index.all_raw_docs()
    pending = index.pending_raw_docs()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Wiki pages", len(pages))
    c2.metric("Raw docs", len(raw))
    c3.metric("Pending", len(pending))
    avg = sum(p["confidence"] or 0 for p in pages) / len(pages) if pages else 0
    c4.metric("Avg confidence", f"{avg:.0%}" if pages else "—")

    from kompyla.presenter.charts import generate_kb_charts

    if st.button("Refresh charts"):
        generate_kb_charts(layout, index)

    charts_dir = layout.outputs / "charts"
    if charts_dir.exists():
        for img in sorted(charts_dir.glob("*.png")):
            st.image(str(img), caption=img.stem.replace("_", " ").title())
