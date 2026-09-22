"""Streamlit UI for browsing, searching, and querying the KB.

Run via:  kompyla serve [--kb path]
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import streamlit as st
import yaml

from kompyla.config import KompylaConfig, load_env_once
from kompyla.llm import SUPPORTED_PROVIDERS, get_provider, provider_availability
from kompyla.schema.generator import generate_schema
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout
from kompyla.ui.views import (
    advanced,
    ask,
    browse,
    compile_view,
    export,
    maintain,
    retrieve,
    search,
    stats,
)

# ---------- arg parsing ----------


def _kb_path_from_args() -> Path:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kb", type=Path, default=None)
    args, _ = parser.parse_known_args()
    if args.kb:
        return Path(args.kb)
    if env := os.getenv("KOMPYLA_KB"):
        return Path(env)
    return Path.cwd()


# ---------- helpers ----------


@st.cache_resource
def _load_kb(
    kb_path_str: str,
) -> tuple[KBLayout, MetaIndex, DomainSchema, KompylaConfig] | None:
    layout = KBLayout(Path(kb_path_str))
    if not layout.schema_file.exists():
        return None
    schema = DomainSchema(
        **yaml.safe_load(layout.schema_file.read_text(encoding="utf-8"))
    )
    # The MetaIndex lives for as long as this cache entry. When the cache is
    # cleared (st.cache_resource.clear()) the old instance is dropped and its
    # weakref.finalize closes the SQLite connection — no manual teardown needed.
    index = MetaIndex(layout.meta_db, layout.root)
    cfg = KompylaConfig.load()
    return layout, index, schema, cfg


# ---------- LLM provider switcher ----------

_DEFAULT_MODELS = {
    "ollama": "llama3.2",
    "anthropic": "claude-sonnet-4-6",
    "openai": "gpt-4o",
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.3-70b-versatile",
}


def _apply_llm_override(cfg: KompylaConfig) -> None:
    """Apply the provider/model the user picked in the sidebar this session.

    The override is a plain {provider, model} command in session_state — never a
    key. API keys stay in cfg, loaded server-side at startup; the UI only selects
    which configured provider to use.
    """
    override = st.session_state.get("llm_override")
    if not override:
        return
    cfg.llm.provider = override["provider"]
    if override.get("model"):
        cfg.llm.model = override["model"]


def _llm_sidebar(cfg: KompylaConfig) -> None:
    available, message = provider_availability(cfg.llm.provider, cfg.llm)
    st.sidebar.caption(
        f"LLM: {'🟢' if available else '🔴'} **{cfg.llm.provider}** · `{cfg.llm.model}`"
    )
    if not available:
        st.sidebar.warning(message)

    with st.sidebar.expander("Change LLM"):
        providers = list(SUPPORTED_PROVIDERS)
        new_provider = st.selectbox(
            "Provider",
            providers,
            index=providers.index(cfg.llm.provider)
            if cfg.llm.provider in providers
            else 0,
        )
        # Pre-flight: only a boolean + guidance string crosses into the UI, never
        # the key itself. Switching to a provider with no key is blocked here.
        p_available, p_message = provider_availability(new_provider, cfg.llm)
        (st.success if p_available else st.warning)(p_message)

        new_model = st.text_input(
            "Model",
            value=_DEFAULT_MODELS.get(new_provider, cfg.llm.model),
            key=f"llm_model_{new_provider}",
        )

        if st.button("Apply", type="primary", disabled=not p_available):
            st.session_state["llm_override"] = {
                "provider": new_provider,
                "model": new_model.strip()
                or _DEFAULT_MODELS.get(new_provider, cfg.llm.model),
            }
            st.rerun()


# ---------- first-run setup ----------


def _setup_screen(kb_path: Path) -> None:
    st.title("Kompyla — First-run setup")
    st.info(
        f"No knowledge base found at **`{kb_path}`**. "
        "Fill in the form below to initialise one."
    )

    with st.form("init_form"):
        domain = st.text_input(
            "Research domain",
            placeholder="e.g. electric vehicles, quantum computing …",
        )
        st.caption(
            "The domain drives the KB schema (page types, entity categories, seed queries). "
            "You can change it later by re-running `kompyla init`."
        )
        submitted = st.form_submit_button("Initialise KB", type="primary")

    if not submitted:
        return
    if not domain.strip():
        st.error("Please enter a domain name.")
        return

    cfg = KompylaConfig.load()
    try:
        llm = get_provider(cfg.llm)
    except Exception as exc:
        st.error(f"Could not load LLM provider: {exc}")
        st.info(
            "Set the appropriate API key environment variable and restart the container, "
            "or configure an Ollama endpoint via `OLLAMA_BASE_URL`."
        )
        return

    with st.spinner(
        f"Generating schema for **{domain.strip()}** using `{llm.model_name}` …"
    ):
        try:
            layout = KBLayout(kb_path)
            layout.create()
            schema = generate_schema(domain.strip(), llm)
            layout.schema_file.write_text(
                yaml.dump(schema.model_dump(), allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            layout.kb_config.write_text(
                yaml.dump({"domain": domain.strip()}, allow_unicode=True),
                encoding="utf-8",
            )
        except Exception as exc:
            st.error(f"Initialisation failed: {exc}")
            return

    st.success(
        f"KB initialised at `{kb_path}` — "
        f"{len(schema.page_types)} page types, "
        f"{len(schema.seed_queries)} seed queries."
    )
    st.info("The page will reload automatically in a moment.")
    st.cache_resource.clear()
    st.rerun()


# ---------- main ----------


def main() -> None:
    # This Streamlit process is the server-side entry point; load .env here once
    # so keys live in-process and are never sent to the browser.
    load_env_once()
    kb_path = _kb_path_from_args()
    loaded = _load_kb(str(kb_path))

    if loaded is None:
        st.set_page_config(
            page_title="Kompyla — Setup", layout="centered", page_icon=None
        )
        _setup_screen(kb_path)
        return

    st.set_page_config(page_title="Kompyla", layout="wide", page_icon=None)
    layout, index, schema, cfg = loaded
    _apply_llm_override(cfg)

    st.sidebar.title("Kompyla")
    st.sidebar.caption(f"Domain: **{schema.domain}**")
    # Show only the KB folder name, not the full server path (M-8): the absolute
    # path would otherwise leak the server's directory layout to every browser.
    st.sidebar.caption(f"KB: `{layout.root.name}`")
    _llm_sidebar(cfg)

    page = st.sidebar.radio(
        "View",
        [
            "Browse",
            "Search",
            "Ask",
            "Retrieve",
            "Compile",
            "Maintain",
            "Export",
            "Stats",
            "Advanced",
        ],
    )

    if page == "Browse":
        browse(layout, index)
    elif page == "Search":
        search(layout, index)
    elif page == "Ask":
        ask(layout, index, schema, cfg)
    elif page == "Retrieve":
        retrieve(layout, index, schema, cfg)
    elif page == "Compile":
        compile_view(layout, index, schema, cfg)
    elif page == "Maintain":
        maintain(layout, index, schema, cfg)
    elif page == "Export":
        export(layout, index)
    elif page == "Stats":
        stats(layout, index)
    elif page == "Advanced":
        advanced(layout, index, schema, cfg)


main()
