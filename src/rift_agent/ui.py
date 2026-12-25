"""Streamlit chat UI: `uv run streamlit run src/rift_agent/ui.py`."""

import streamlit as st

from rift_agent.agent import build_agent, extract_trace
from rift_agent.config import DB_PATH, get_model_name
from rift_agent.db import connect

st.set_page_config(page_title="Riftbound Assistant", page_icon="🃏")
st.title("Riftbound Assistant")

if not DB_PATH.exists():
    st.error("No database yet. Run `uv run rift setup` first.")
    st.stop()

if "agent" not in st.session_state:
    st.session_state.update(agent=build_agent(connect(read_only=True)), history=None, messages=[])

with st.sidebar:
    st.caption(f"Model: {get_model_name()}")
    if st.button("New chat"):
        st.session_state.update(history=None, messages=[])
        st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if trace := message.get("trace"):
            with st.expander(f"Tool calls ({len(trace)})"):
                st.json(trace)

if prompt := st.chat_input("Ask about Riftbound rules, cards or interactions..."):
    with st.spinner("Thinking..."):
        result = st.session_state.agent.run_sync(prompt, message_history=st.session_state.history)
    st.session_state.history = result.all_messages()
    st.session_state.messages += [
        {"role": "user", "content": prompt},
        {
            "role": "assistant",
            "content": result.output,
            "trace": extract_trace(result.new_messages()),
        },
    ]
    st.rerun()
