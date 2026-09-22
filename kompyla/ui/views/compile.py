from __future__ import annotations

from pathlib import Path

import streamlit as st

from kompyla.config import KompylaConfig
from kompyla.llm import get_provider
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def compile_view(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    from kompyla.compiler.compile import compile_document
    from kompyla.compiler.ingest import ingest_raw
    from kompyla.compiler.linker import rebuild_master_index

    st.header("Compile")

    ingest_raw(layout, index)
    pending = index.pending_raw_docs()

    last_fetch = st.session_state.get("last_fetch", 0)
    col1, col2 = st.columns(2)
    col1.metric("Pending docs", len(pending))
    if last_fetch:
        col2.info(f"{last_fetch} new doc(s) from last Retrieve")

    if not pending:
        st.info("No pending documents to compile.")
        return

    if st.button("Compile all pending", type="primary"):
        llm = get_provider(cfg.llm)
        compiled = 0
        errors: list[tuple[str, str]] = []
        progress = st.progress(0)
        status_line = st.empty()

        with st.status(
            f"Compiling {len(pending)} doc(s) with {cfg.llm.model}…", expanded=True
        ) as s:
            for i, row in enumerate(pending):
                raw_path = Path(row["path"])
                status_line.write(f"`{raw_path.name}` …")
                try:
                    wiki_path = compile_document(raw_path, layout, schema, llm, index)
                    if wiki_path:
                        st.write(f"  `{raw_path.name}` → `wiki/{wiki_path.name}`")
                        compiled += 1
                    else:
                        st.write(f"  `{raw_path.name}` — skipped (empty)")
                except Exception as exc:
                    errors.append((raw_path.name, str(exc)))
                    st.write(f"  `{raw_path.name}` — error: {exc}")
                progress.progress((i + 1) / len(pending))

            rebuild_master_index(layout, index)
            status_line.empty()
            s.update(label=f"Done — {compiled} page(s) written", state="complete")

        if errors:
            with st.expander(f"{len(errors)} error(s)"):
                for name, msg in errors:
                    st.error(f"`{name}`: {msg}")

        st.success(f"{compiled} page(s) written. Index updated.")
        st.session_state.pop("last_fetch", None)
        st.cache_resource.clear()
