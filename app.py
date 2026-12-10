"""Agentic Activation Copilot: Streamlit app.

Three pages (tabs):
1. Run agent   - pick accounts and let Claude propose next best actions
2. Review queue - Approve / Edit / Reject each proposal, plus thumbs up/down
3. Metrics     - the numbers for your write-up and resume, with CSV downloads
"""
import json

import anthropic
import streamlit as st

import agent
import crm

st.set_page_config(page_title="Activation Copilot", page_icon="🎯", layout="wide")
conn = crm.init_db()


def get_client():
    """Reads the API key from Streamlit Secrets. Never put the key in this file."""
    key = st.secrets.get("ANTHROPIC_API_KEY", "") if hasattr(st, "secrets") else ""
    return anthropic.Anthropic(api_key=key) if key else None


try:
    client = get_client()
except Exception:          # no secrets file at all
    client = None

# ---------- Sidebar ----------
with st.sidebar:
    st.title("🎯 Activation Copilot")
    st.caption("An agent that reads intent signals, proposes the next best action, "
               "and acts only after a person approves. Synthetic data only.")
    if client:
        st.success(f"Connected to Claude ({agent.MODEL})")
    else:
        st.warning("Demo mode: no API key found, so a simple rule-based agent stands in. "
                   "Add ANTHROPIC_API_KEY in Secrets to use Claude.")
    st.divider()
    if st.button("Reset demo data", help="Clears all logs and reloads the 50 fake accounts."):
        crm.reset_demo(conn)
        st.rerun()

tab_run, tab_review, tab_metrics = st.tabs(["1 · Run agent", "2 · Review queue", "3 · Metrics"])

# ---------- 1. Run agent ----------
with tab_run:
    accounts = crm.list_accounts(conn)
    st.subheader("Accounts in the CRM")
    st.dataframe(accounts[["account_id", "name", "industry", "stage", "owner_rep",
                           "do_not_contact", "in_sequence", "last_activity"]],
                 hide_index=True, height=260)
    options = [f"{r.account_id} · {r.name}" for r in accounts.itertuples()]
    picked = st.multiselect("Accounts for the agent to review", options, default=options[:3])
    if st.button("Run agent", type="primary", disabled=not picked):
        progress = st.progress(0.0)
        for i, label in enumerate(picked):
            acct_id = label.split(" · ")[0]
            with st.status(f"Reviewing {label}", expanded=False) as status:
                try:
                    res = (agent.run_agent(conn, client, acct_id) if client
                           else agent.run_demo_agent(conn, acct_id))
                    st.write(res["summary"] or res["error"])
                    status.update(label=f"{label}: {res['proposals']} proposal(s)",
                                  state="error" if res["error"] else "complete")
                except anthropic.AuthenticationError:
                    status.update(label="Your API key was rejected. Check Secrets.", state="error")
                    break
                except anthropic.RateLimitError:
                    status.update(label="Rate limited. Wait a minute and try again.", state="error")
                    break
                except anthropic.APIError as e:
                    status.update(label=f"{label}: API error ({e.__class__.__name__})", state="error")
            progress.progress((i + 1) / len(picked))
        st.success("Done. Open the Review queue tab.")

# ---------- 2. Review queue ----------
ACTION_LABEL = {"draft_email": "✉️ Draft email", "add_to_sequence": "🔁 Add to sequence",
                "create_task": "📋 Task for rep"}

with tab_review:
    pending = crm.pending_proposals(conn)
    st.subheader(f"Pending proposals ({len(pending)})")
    if pending.empty:
        st.info("Nothing to review. Run the agent first.")
    for p in pending.itertuples():
        params = json.loads(p.params)
        with st.container(border=True):
            left, right = st.columns([3, 2])
            with left:
                st.markdown(f"**{ACTION_LABEL.get(p.action, p.action)}** · "
                            f"{p.account_name} ({p.account_id})")
                st.markdown(f"_Why:_ {p.reason}")
                if isinstance(p.guardrail_flag, str):
                    st.error(f"Guardrail: {p.guardrail_flag.replace('_', ' ')}. "
                             "Approving will be blocked.")
            with right:
                edited = st.text_area("Details (edit before approving if needed)",
                                      json.dumps(params, indent=2), key=f"edit{p.proposal_id}",
                                      height=150)
            b1, b2, b3, b4, b5 = st.columns(5)
            if b1.button("✅ Approve", key=f"ok{p.proposal_id}"):
                try:
                    new = json.loads(edited)
                except json.JSONDecodeError:
                    st.error("The details are not valid JSON.")
                    st.stop()
                status = "approved" if new == params else "edited"
                ok, note = crm.decide(conn, p.proposal_id, status,
                                      edited_params=new if status == "edited" else None)
                st.toast(f"{status.title()}: {note}")
                st.rerun()
            if b2.button("❌ Reject", key=f"no{p.proposal_id}"):
                crm.decide(conn, p.proposal_id, "rejected",
                           reject_reason=st.session_state.get(f"why{p.proposal_id}") or None)
                st.rerun()
            b3.text_input("Reject reason", key=f"why{p.proposal_id}",
                          label_visibility="collapsed", placeholder="Reject reason (optional)")
            if b4.button("👍", key=f"up{p.proposal_id}", help="Good suggestion"):
                crm.set_feedback(conn, p.proposal_id, "up")
                st.toast("Thanks, logged 👍")
            if b5.button("👎", key=f"down{p.proposal_id}", help="Bad suggestion"):
                crm.set_feedback(conn, p.proposal_id, "down")
                st.toast("Thanks, logged 👎")

# ---------- 3. Metrics ----------
with tab_metrics:
    st.subheader("Copilot metrics")
    runs = crm.all_runs(conn)
    if not runs.empty and (runs["mode"] == "demo").any():
        st.caption("⚠️ Some runs used the demo agent. Use Reset demo data before a real "
                   "Claude session so your numbers only reflect Claude.")
    m = crm.metrics(conn)
    cols = st.columns(4)
    for i, (name, value) in enumerate(m.items()):
        cols[i % 4].metric(name, "–" if value is None else value)

    st.markdown("**Decision log** (every proposal and what happened to it)")
    log = crm.all_proposals(conn)
    st.dataframe(log, hide_index=True)
    c1, c2 = st.columns(2)
    c1.download_button("Download decision log (CSV)", log.to_csv(index=False),
                       "decision_log.csv", "text/csv")
    c2.download_button("Download agent runs (CSV)", runs.to_csv(index=False),
                       "agent_runs.csv", "text/csv")
    st.caption("Streamlit Community Cloud can wipe the database when the app restarts. "
               "Download the CSVs after each session and keep them in a Google Sheet.")
