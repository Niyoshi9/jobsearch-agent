"""Minimal chat UI.  streamlit run ui/app.py   (API_URL env var points at the FastAPI service)"""
import os
import uuid

import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000")
st.set_page_config(page_title="Job Search Agent", page_icon="🔎")
st.title("🔎 Job Search Agent")

if "uid" not in st.session_state:
    st.session_state.uid = f"web-{uuid.uuid4().hex[:10]}"
    st.session_state.conv = None
    st.session_state.msgs = []

with st.sidebar:
    st.caption("Your anonymous id (preferences are remembered per id)")
    st.session_state.uid = st.text_input("User id", st.session_state.uid)
    if st.button("New conversation"):
        st.session_state.conv, st.session_state.msgs = None, []


def feedback(job_id: int, event: str):
    requests.post(f"{API}/feedback", json={"user_id": st.session_state.uid, "job_id": job_id, "event_type": event}, timeout=20)


for i, m in enumerate(st.session_state.msgs):
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        for j in m.get("jobs", []):
            c1, c2, c3 = st.columns([6, 1, 1])
            c1.markdown(f"**{j['title']}** · {j['company']} · {j['location']}  \n[{j['url']}]({j['url']})" if j.get("url") else f"**{j['title']}** · {j['company']}")
            if c2.button("💾", key=f"s{i}{j['id']}", help="Save"):
                feedback(j["id"], "save"); st.toast("Saved")
            if c3.button("👎", key=f"d{i}{j['id']}", help="Not interested"):
                feedback(j["id"], "dismiss"); st.toast("Got it, showing less like this")

if prompt := st.chat_input("e.g. remote backend roles in Bangalore, Python, 0-1 years, no unpaid stuff"):
    st.session_state.msgs.append({"role": "user", "content": prompt})
    try:
        r = requests.post(f"{API}/chat", json={"user_id": st.session_state.uid, "message": prompt,
                                               "conversation_id": st.session_state.conv}, timeout=120)
        r.raise_for_status()
        d = r.json()
        st.session_state.conv = d["conversation_id"]
        st.session_state.msgs.append({"role": "assistant", "content": d["answer"], "jobs": d["jobs"]})
    except Exception as e:  # noqa: BLE001
        st.session_state.msgs.append({"role": "assistant", "content": f"Error: {e}"})
    st.rerun()
