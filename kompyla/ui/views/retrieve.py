from __future__ import annotations

import streamlit as st

from kompyla.config import KompylaConfig
from kompyla.llm import get_provider
from kompyla.retriever.base import FetchedDoc
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def retrieve(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    st.header("Retrieve")
    tab_fetch, tab_search = st.tabs(["Fetch URL", "Search Sources"])

    with tab_fetch:
        st.subheader("Fetch a single URL")
        url = st.text_input("URL", placeholder="https://… or https://youtu.be/…")
        if st.button("Fetch", disabled=not url.strip()):
            from kompyla.retriever.extractor import extract_url
            from kompyla.retriever.orchestrator import content_hash, save_doc
            from kompyla.retriever.youtube import YouTubeConnector

            url = url.strip()
            is_youtube = "youtube.com" in url or "youtu.be" in url

            with st.status("Fetching…", expanded=True) as s:
                try:
                    if is_youtube:
                        s.update(label="Fetching YouTube transcript…")
                        doc = YouTubeConnector(
                            languages=cfg.retrieval.youtube_languages
                        ).fetch_url(url)
                        if doc is None:
                            st.error(
                                "Could not fetch transcript (disabled, missing, or invalid URL)."
                            )
                            s.update(label="Failed", state="error")
                            st.stop()
                    else:
                        s.update(label="Extracting web page…")
                        content = extract_url(url)
                        if not content:
                            st.error("Failed to fetch or extract content from URL.")
                            s.update(label="Failed", state="error")
                            st.stop()
                        doc = FetchedDoc(
                            title=url, url=url, content=content, source_type="web"
                        )

                    h = content_hash(doc.content)
                    if index.find_by_hash(h):
                        st.warning("Already in raw/ (content hash match) — skipped.")
                        s.update(label="Skipped — already exists", state="complete")
                    else:
                        doc.metadata["_content_hash"] = h
                        path = save_doc(doc, layout)
                        index.upsert_raw_doc(
                            path,
                            url=doc.url,
                            source_type=doc.source_type,
                            relevance_score=doc.relevance_score,
                            content_hash=h,
                            title=doc.title,
                        )
                        st.success(f"Saved → `{path.relative_to(layout.root)}`")
                        s.update(label="Done", state="complete")
                        st.session_state["last_fetch"] = 1
                        st.cache_resource.clear()
                except Exception as exc:
                    st.error(f"Failed: {exc}")
                    s.update(label="Error", state="error")

    with tab_search:
        st.subheader("Search Sources")
        query_input = st.text_input(
            "Query",
            placeholder="Leave empty to use schema seed queries",
        )
        all_sources = ["web", "arxiv", "github", "rss", "youtube"]
        default_sources = [s for s in cfg.retrieval.enabled_sources if s in all_sources]
        selected_sources = st.multiselect(
            "Sources", all_sources, default=default_sources
        )
        max_results = st.slider(
            "Max results per source", 1, 20, cfg.retrieval.max_per_source
        )
        skip_relevance = st.checkbox(
            "Skip relevance filter",
            value=not cfg.retrieval.use_relevance_filter,
        )

        if st.button("Search", disabled=not selected_sources):
            from kompyla.filter.relevance import RelevanceScorer
            from kompyla.retriever import (
                ArxivConnector,
                GitHubConnector,
                RSSConnector,
                WebSearchConnector,
                YouTubeConnector,
            )
            from kompyla.retriever.orchestrator import RetrievalOrchestrator

            rcfg = cfg.retrieval
            available = {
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
            connectors = [available[s] for s in selected_sources if s in available]
            queries = (
                [query_input.strip()] if query_input.strip() else schema.seed_queries
            )
            scorer = None if skip_relevance else RelevanceScorer(get_provider(cfg.llm))

            with st.status("Searching…", expanded=True) as s:
                s.update(
                    label=f"Querying {len(connectors)} source(s) with {len(queries)} quer{'y' if len(queries) == 1 else 'ies'}…"
                )
                try:
                    orch = RetrievalOrchestrator(
                        connectors=connectors,
                        layout=layout,
                        index=index,
                        relevance_scorer=scorer,
                        max_per_source=max_results,
                        min_relevance=rcfg.min_relevance,
                    )
                    summary = orch.search(queries, schema=schema)
                    s.update(label="Done", state="complete")
                except Exception as exc:
                    st.error(f"Search failed: {exc}")
                    s.update(label="Error", state="error")
                    st.stop()

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Fetched", summary["fetched"])
            col2.metric("After dedup", summary["after_dedup"])
            col3.metric("Accepted", summary["accepted"])
            col4.metric("Saved", summary["saved"])

            if summary["saved"] > 0:
                st.session_state["last_fetch"] = summary["saved"]
                st.info(
                    f"{summary['saved']} new doc(s) saved — go to **Compile** to fold them into the wiki."
                )
                st.cache_resource.clear()
            else:
                st.info("No new documents saved (all filtered or already indexed).")
