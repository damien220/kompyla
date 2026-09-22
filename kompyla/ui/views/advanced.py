from __future__ import annotations

from pathlib import Path

import streamlit as st
import yaml

from kompyla.config import KompylaConfig
from kompyla.llm import get_provider
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def advanced(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    st.header("Advanced")
    tab_synth, tab_crossref = st.tabs(["Synth Q&A", "Crossref"])

    with tab_synth:
        _synth_tab(layout, index, cfg)

    with tab_crossref:
        _crossref_tab(layout, index, cfg)


def _synth_tab(layout: KBLayout, index: MetaIndex, cfg: KompylaConfig) -> None:
    st.subheader("Generate training data")
    st.caption(
        "Produces a JSONL file of (prompt, completion) pairs from high-confidence "
        "wiki pages, suitable for fine-tuning LLMs."
    )

    pages = index.all_pages()
    min_conf = st.slider("Min confidence", 0.5, 1.0, 0.7, 0.05)
    eligible = [p for p in pages if (p["confidence"] or 0) >= min_conf]
    st.caption(f"{len(eligible)} page(s) eligible at this threshold.")

    pairs_per_page = st.number_input(
        "Q&A pairs per page", min_value=1, max_value=10, value=3
    )

    if st.button("Generate training data", type="primary", disabled=not eligible):
        from kompyla.synth.generator import generate_training_data, save_training_data

        llm = get_provider(cfg.llm)
        layout.outputs.mkdir(parents=True, exist_ok=True)
        target = layout.outputs / "training_data.jsonl"

        with st.status(
            f"Generating {pairs_per_page} pair(s) × {len(eligible)} page(s) "
            f"using {cfg.llm.model}…",
            expanded=True,
        ) as s:
            try:
                records = generate_training_data(
                    layout,
                    index,
                    llm,
                    min_confidence=min_conf,
                    pairs_per_page=int(pairs_per_page),
                )
                save_training_data(records, target)
                s.update(label=f"Done — {len(records)} record(s)", state="complete")
            except Exception as exc:
                st.error(f"Generation failed: {exc}")
                s.update(label="Error", state="error")
                st.stop()

        st.download_button(
            label=f"Download {target.name} ({len(records)} records)",
            data=target.read_bytes(),
            file_name=target.name,
            mime="application/x-ndjson",
        )


def _crossref_tab(layout: KBLayout, index: MetaIndex, cfg: KompylaConfig) -> None:
    st.subheader("Cross-reference with another KB")
    st.caption("Finds pages with overlapping topics between this KB and a second one.")

    target_path_str = st.text_input(
        "Path to second KB",
        placeholder="/path/to/other_kb",
    )
    threshold = st.slider("Similarity threshold (Jaccard)", 0.05, 0.5, 0.15, 0.05)
    use_llm = st.checkbox("Annotate connections with LLM notes (slower)")

    if st.button(
        "Find connections", type="primary", disabled=not target_path_str.strip()
    ):
        import pandas as pd

        from kompyla.crossref.bridge import find_connections, write_crossref_report

        target_path = Path(target_path_str.strip())
        target_layout = KBLayout(target_path)

        if not target_layout.schema_file.exists():
            st.error(f"No Kompyla KB found at `{target_path}` — schema file missing.")
            st.stop()

        target_index = MetaIndex(target_layout.meta_db, target_layout.root)
        target_domain = (
            yaml.safe_load(target_layout.kb_config.read_text(encoding="utf-8")).get(
                "domain", target_path.name
            )
            if target_layout.kb_config.exists()
            else target_path.name
        )
        llm = get_provider(cfg.llm) if use_llm else None

        with st.status(
            f"Comparing `{layout.root.name}` ↔ `{target_domain}`…",
            expanded=True,
        ) as s:
            try:
                results = find_connections(
                    layout,
                    index,
                    target_layout,
                    target_index,
                    threshold=threshold,
                    llm=llm,
                )
                target_index.close()
                report_path = write_crossref_report(results, layout, target_domain)
                s.update(label=f"Done — {len(results)} connection(s)", state="complete")
            except Exception as exc:
                st.error(f"Crossref failed: {exc}")
                s.update(label="Error", state="error")
                st.stop()

        st.metric("Connections found", len(results))

        if results:
            import pandas as pd

            df = pd.DataFrame(
                [
                    {
                        "Source page": r.source_title,
                        "Target page": r.target_title,
                        "Similarity": f"{r.similarity:.0%}",
                        "Shared terms": ", ".join(r.shared_terms[:6]),
                        "Note": r.note or "",
                    }
                    for r in results
                ]
            )
            st.dataframe(df, use_container_width=True)

            st.download_button(
                label=f"Download report ({report_path.name})",
                data=report_path.read_bytes(),
                file_name=report_path.name,
                mime="text/markdown",
            )
        else:
            st.info("No overlapping pages found above the similarity threshold.")
