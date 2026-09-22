from __future__ import annotations

import streamlit as st

from kompyla.config import KompylaConfig
from kompyla.llm import get_provider
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def maintain(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    st.header("Maintain")
    tab_lint, tab_gaps, tab_feedback, tab_schedule = st.tabs(
        ["Lint", "Gaps", "Feedback", "Schedule"]
    )

    with tab_lint:
        _lint_tab(layout, index)

    with tab_gaps:
        _gaps_tab(layout, index, schema, cfg)

    with tab_feedback:
        _feedback_tab(layout, index)

    with tab_schedule:
        _schedule_tab(layout, index, schema, cfg)


def _lint_tab(layout: KBLayout, index: MetaIndex) -> None:
    stale_days = st.number_input("Stale threshold (days)", min_value=1, value=180)
    conf_threshold = st.slider("Low-confidence threshold", 0.0, 1.0, 0.6, 0.05)

    if st.button("Run lint"):
        import pandas as pd

        from kompyla.evolver.lint import (
            find_broken_links,
            find_low_confidence_pages,
            find_orphan_pages,
            find_stale_pages,
            lint_kb,
        )

        with st.status("Running lint…", expanded=True) as s:
            out = lint_kb(
                layout, index, days_stale=int(stale_days), conf_threshold=conf_threshold
            )
            pages = index.all_pages()
            broken = find_broken_links(layout, pages)
            low_conf = find_low_confidence_pages(pages, threshold=conf_threshold)
            stale = find_stale_pages(pages, days=int(stale_days))
            orphans = find_orphan_pages(layout, pages)
            s.update(label="Done", state="complete")

        with st.expander(f"Broken links ({len(broken)})"):
            if broken:
                st.dataframe(
                    pd.DataFrame(broken, columns=["Source", "Broken link"]),
                    use_container_width=True,
                )
            else:
                st.info("No broken links.")

        with st.expander(
            f"Low-confidence pages ({len(low_conf)}, < {conf_threshold:.0%})"
        ):
            if low_conf:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Title": p["title"],
                                "Confidence": f"{(p['confidence'] or 0):.0%}",
                            }
                            for p in low_conf
                        ]
                    ),
                    use_container_width=True,
                )
            else:
                st.info("All pages above threshold.")

        with st.expander(f"Stale pages ({len(stale)}, > {int(stale_days)} days)"):
            if stale:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Title": p["title"],
                                "Updated": (p["updated_at"] or "")[:10],
                            }
                            for p in stale
                        ]
                    ),
                    use_container_width=True,
                )
            else:
                st.info("No stale pages.")

        with st.expander(f"Orphan pages ({len(orphans)})"):
            if orphans:
                st.dataframe(
                    pd.DataFrame([{"Title": p["title"]} for p in orphans]),
                    use_container_width=True,
                )
            else:
                st.info("No orphan pages.")

        st.caption(f"Report saved → `{out.relative_to(layout.root)}`")


def _gaps_tab(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    skip_llm = st.checkbox("Skip LLM topic suggestions (broken-link gaps only)")

    if st.button("Detect gaps"):
        from kompyla.evolver.gaps import detect_gaps

        llm = None if skip_llm else get_provider(cfg.llm)
        with st.status("Detecting gaps…", expanded=True) as s:
            gap_result = detect_gaps(layout, index, schema, llm)
            s.update(label="Done", state="complete")
        st.session_state["gap_result"] = gap_result

    result: dict | None = st.session_state.get("gap_result")
    if result is not None:
        broken_q = result["broken_link_queries"]
        topic_q = result["topic_gap_queries"]

        col1, col2 = st.columns(2)
        col1.metric("Broken-link gaps", len(broken_q))
        col2.metric("LLM topic gaps", len(topic_q))

        with st.expander(f"Broken-link queries ({len(broken_q)})"):
            for q in broken_q:
                st.write(f"- {q}")

        with st.expander(f"Topic-gap queries ({len(topic_q)})"):
            for q in topic_q:
                st.write(f"- {q}")

        all_queries = list(dict.fromkeys(broken_q + topic_q))
        if (
            all_queries
            and st.checkbox("Auto-fill detected gaps")
            and st.button("Fill gaps via retrieval")
        ):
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
            connectors = [available[s] for s in rcfg.enabled_sources if s in available]
            scorer = (
                RelevanceScorer(get_provider(cfg.llm))
                if rcfg.use_relevance_filter
                else None
            )

            with st.status(
                f"Auto-filling {len(all_queries)} quer{'y' if len(all_queries) == 1 else 'ies'}…",
                expanded=True,
            ) as s:
                try:
                    orch = RetrievalOrchestrator(
                        connectors=connectors,
                        layout=layout,
                        index=index,
                        relevance_scorer=scorer,
                        min_relevance=rcfg.min_relevance,
                        max_per_source=rcfg.max_per_source,
                    )
                    summary = orch.search(all_queries, schema=schema)
                    s.update(label="Done", state="complete")
                except Exception as exc:
                    st.error(f"Auto-fill failed: {exc}")
                    s.update(label="Error", state="error")
                    st.stop()

            st.success(
                f"{summary['saved']} new doc(s) saved — go to **Compile** to fold them in."
            )
            st.session_state["last_fetch"] = summary["saved"]
            st.cache_resource.clear()


def _feedback_tab(layout: KBLayout, index: MetaIndex) -> None:
    from kompyla.feedback.store import VALID_SIGNALS, FeedbackStore

    store = FeedbackStore(layout.feedback_db)
    sub_add, sub_view, sub_apply = st.tabs(["Add", "View", "Apply"])

    with sub_add:
        pages = index.all_pages()
        titles = [p["title"] for p in pages]
        if not titles:
            st.info("No wiki pages yet.")
        else:
            page_title = st.selectbox("Page", titles)
            signal = st.radio("Signal", sorted(VALID_SIGNALS), horizontal=True)
            note = st.text_input("Note (optional)")
            if st.button("Record feedback"):
                store.add(page_title, signal, note)
                st.success(f"Recorded: `{page_title}` → {signal}")

    with sub_view:
        import pandas as pd

        rows = store.all_feedback()
        if rows:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Page": r["page_title"],
                            "Signal": r["signal"],
                            "Note": r["note"] or "",
                            "Date": r["created_at"][:10],
                        }
                        for r in rows[:50]
                    ]
                ),
                use_container_width=True,
            )
        else:
            st.info("No feedback recorded yet.")

    with sub_apply:
        st.write("Adjust confidence scores based on accumulated feedback signals.")
        if st.button("Apply to confidence scores", type="primary"):
            from kompyla.feedback.apply import apply_feedback as _apply_fb

            result = _apply_fb(layout, index, store)
            st.success(
                f"{result['updated']} page(s) updated, {result['skipped']} skipped."
            )
            if result["flagged_for_research"]:
                with st.expander(
                    f"Flagged for re-research ({len(result['flagged_for_research'])})"
                ):
                    for t in result["flagged_for_research"]:
                        st.write(f"- {t}")
            st.cache_resource.clear()

    store.close()


def _schedule_tab(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    from kompyla.scheduler.schedule import (
        is_due,
        load_schedule,
        mark_ran,
        save_schedule,
    )

    sched = load_schedule(layout)

    col1, col2, col3 = st.columns(3)
    col1.metric("Status", "Enabled" if sched["enabled"] else "Disabled")
    col2.metric("Interval", f"{sched['interval_hours']}h")
    col3.metric("Last run", (sched.get("last_run_at") or "Never")[:10])

    if is_due(sched):
        st.info("A scheduled run is due now.")

    st.divider()

    enabled = st.toggle("Enable scheduled runs", value=bool(sched["enabled"]))
    interval = st.number_input(
        "Interval (hours)",
        min_value=1,
        max_value=168,
        value=int(sched["interval_hours"]),
    )

    if st.button("Save schedule"):
        sched["enabled"] = enabled
        sched["interval_hours"] = interval
        save_schedule(layout, sched)
        st.success("Schedule saved.")

    st.divider()
    st.caption(
        "**Run now** executes a full retrieve → compile → lint → gaps cycle. "
        "The `--daemon` mode (background polling) is CLI-only."
    )
    if st.button("Run now", type="primary"):
        from kompyla.scheduler.runner import run_cycle

        with st.status("Running full cycle…", expanded=True) as s:
            try:
                result = run_cycle(layout, index, schema, cfg)
                mark_ran(layout, load_schedule(layout))
                s.update(label="Done", state="complete")
            except Exception as exc:
                st.error(f"Cycle failed: {exc}")
                s.update(label="Error", state="error")
                st.stop()

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Docs fetched", result.get("searched", 0))
        c2.metric("Pages compiled", result.get("compiled", 0))
        c3.metric("Gap queries", result.get("gap_queries", 0))
        c4.metric("Errors", len(result.get("errors", [])))

        if result.get("errors"):
            with st.expander(f"{len(result['errors'])} error(s)"):
                for e in result["errors"]:
                    st.error(e)

        st.cache_resource.clear()
