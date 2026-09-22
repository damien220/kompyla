from __future__ import annotations

import streamlit as st

from kompyla.config import KompylaConfig
from kompyla.llm import get_provider
from kompyla.query.qa import answer_question
from kompyla.schema.models import DomainSchema
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout


def ask(
    layout: KBLayout, index: MetaIndex, schema: DomainSchema, cfg: KompylaConfig
) -> None:
    st.header("Ask")
    question = st.text_area("Question", "", height=100)
    save = st.checkbox("Save answer back to wiki as synthesis page", value=False)
    if st.button("Ask", disabled=not question.strip()):
        with st.spinner(f"Thinking with {cfg.llm.model} ..."):
            llm = get_provider(cfg.llm)
            answer, saved = answer_question(
                question, layout, index, schema, llm, save_as_page=save
            )
        st.markdown(answer)
        if saved:
            st.success(f"Saved as `{saved.relative_to(layout.root)}`")
