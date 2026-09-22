from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import streamlit as st

from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout

_MIME = {
    "html": "text/html",
    "md": "text/markdown",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
    "marp": "text/markdown",
}


def export(layout: KBLayout, index: MetaIndex) -> None:
    from kompyla.presenter import (
        bundle_kb_markdown,
        generate_kb_charts,
        html_to_pdf,
        md_to_docx,
        md_to_pptx,
        page_to_marp,
        render_kb_html,
        render_marp_html,
        render_page_html,
    )
    from kompyla.presenter.pdf_export import PDFExportNotAvailableError

    st.header("Export")
    tab_page, tab_slides, tab_charts = st.tabs(["Page export", "Slides", "Charts"])

    pages = index.all_pages()
    titles = [p["title"] for p in pages]

    with tab_page:
        _page_export_tab(
            layout,
            index,
            pages,
            titles,
            PDFExportNotAvailableError,
            bundle_kb_markdown,
            render_kb_html,
            render_page_html,
            md_to_docx,
            md_to_pptx,
            page_to_marp,
            html_to_pdf,
        )

    with tab_slides:
        _slides_tab(layout, pages, titles, page_to_marp, render_marp_html)

    with tab_charts:
        _charts_tab(layout, index, generate_kb_charts)


def _page_export_tab(
    layout: KBLayout,
    index: MetaIndex,
    pages: list[dict],
    titles: list[str],
    pdf_export_not_available_error: type[Exception],
    bundle_kb_markdown: Callable[..., Any],
    render_kb_html: Callable[..., Any],
    render_page_html: Callable[..., Any],
    md_to_docx: Callable[..., Any],
    md_to_pptx: Callable[..., Any],
    page_to_marp: Callable[..., Any],
    html_to_pdf: Callable[..., Any],
) -> None:
    export_kb = st.checkbox("Export entire KB")

    if export_kb:
        fmt_kb = st.selectbox("Format", ["html", "md"], key="fmt_kb")
        if st.button("Export KB", type="primary"):
            layout.outputs.mkdir(parents=True, exist_ok=True)
            with st.status("Exporting…", expanded=False) as s:
                try:
                    if fmt_kb == "md":
                        text = bundle_kb_markdown(layout, index)
                        target = layout.outputs / "kb_bundle.md"
                        target.write_text(text, encoding="utf-8")
                    else:
                        text = render_kb_html(layout, index)
                        target = layout.outputs / "kb_index.html"
                        target.write_text(text, encoding="utf-8")
                    s.update(label="Done", state="complete")
                except Exception as exc:
                    st.error(f"Export failed: {exc}")
                    s.update(label="Error", state="error")
                    st.stop()
            st.download_button(
                label=f"Download {target.name}",
                data=target.read_bytes(),
                file_name=target.name,
                mime=_MIME[fmt_kb],
            )
    else:
        if not titles:
            st.info("No wiki pages yet — compile some documents first.")
        else:
            chosen_title = st.selectbox("Page", titles, key="export_page")
            fmt = st.selectbox(
                "Format", ["html", "md", "docx", "pptx", "pdf", "marp"], key="fmt_page"
            )
            if st.button("Export", type="primary"):
                page = next(p for p in pages if p["title"] == chosen_title)
                wiki_path = Path(page["wiki_path"])
                md_text = wiki_path.read_text(encoding="utf-8")
                layout.outputs.mkdir(parents=True, exist_ok=True)
                base = layout.outputs / wiki_path.stem

                with st.status("Exporting…", expanded=False) as s:
                    try:
                        if fmt == "md":
                            target = base.with_suffix(".md")
                            target.write_text(md_text, encoding="utf-8")
                        elif fmt == "html":
                            target = base.with_suffix(".html")
                            target.write_text(
                                render_page_html(wiki_path), encoding="utf-8"
                            )
                        elif fmt == "docx":
                            target = base.with_suffix(".docx")
                            md_to_docx(md_text, target, title=chosen_title)
                        elif fmt == "pptx":
                            target = base.with_suffix(".pptx")
                            md_to_pptx(md_text, target, deck_title=chosen_title)
                        elif fmt == "marp":
                            target = base.with_suffix(".marp.md")
                            target.write_text(page_to_marp(wiki_path), encoding="utf-8")
                        elif fmt == "pdf":
                            target = base.with_suffix(".pdf")
                            html_to_pdf(render_page_html(wiki_path), target)
                        s.update(label="Done", state="complete")
                    except pdf_export_not_available_error as exc:
                        st.error(str(exc))
                        s.update(label="Error", state="error")
                        st.stop()
                    except Exception as exc:
                        st.error(f"Export failed: {exc}")
                        s.update(label="Error", state="error")
                        st.stop()

                st.download_button(
                    label=f"Download {target.name}",
                    data=target.read_bytes(),
                    file_name=target.name,
                    mime=_MIME[fmt],
                )


def _slides_tab(
    layout: KBLayout,
    pages: list[dict],
    titles: list[str],
    page_to_marp: Callable[..., Any],
    render_marp_html: Callable[..., Any],
) -> None:
    if not titles:
        st.info("No wiki pages yet.")
        return

    slide_title = st.selectbox("Page", titles, key="slides_page")
    show_preview = st.checkbox("Show HTML preview inline")

    if st.button("Generate Marp slides", type="primary"):
        page = next(p for p in pages if p["title"] == slide_title)
        wiki_path = Path(page["wiki_path"])
        layout.outputs.mkdir(parents=True, exist_ok=True)

        with st.status("Generating slides…", expanded=False) as s:
            try:
                marp_md = page_to_marp(wiki_path)
                target = layout.outputs / f"{wiki_path.stem}.marp.md"
                target.write_text(marp_md, encoding="utf-8")
                s.update(label="Done", state="complete")
            except Exception as exc:
                st.error(f"Slide generation failed: {exc}")
                s.update(label="Error", state="error")
                st.stop()

        st.download_button(
            label=f"Download {target.name}",
            data=target.read_bytes(),
            file_name=target.name,
            mime="text/markdown",
        )

        if show_preview:
            st.html(render_marp_html(marp_md))


def _charts_tab(
    layout: KBLayout, index: MetaIndex, generate_kb_charts: Callable[..., Any]
) -> None:
    if st.button("Regenerate charts"):
        with st.status("Generating charts…", expanded=False) as s:
            paths = generate_kb_charts(layout, index)
            s.update(label=f"{len(paths)} chart(s) generated", state="complete")
        if not paths:
            st.info("No data to chart yet.")

    charts_dir = layout.outputs / "charts"
    if charts_dir.exists():
        imgs = sorted(charts_dir.glob("*.png"))
        if imgs:
            for img in imgs:
                st.image(str(img), caption=img.stem.replace("_", " ").title())
        else:
            st.info("No charts yet — click Regenerate charts.")
    else:
        st.info("No charts yet — click Regenerate charts.")
