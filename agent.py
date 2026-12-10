"""The agent: Claude reads an account, decides the next best action, and proposes it.

How the approval gate works:
- Read tools (read_account, list_signals) run immediately.
- Write tools (draft_email, add_to_sequence, create_task) never run here. When Claude
  calls one, we save it as a *proposal* and tell Claude it is waiting for a person.
  It only runs in the CRM after someone clicks Approve in the app.
"""
import json
import time

import crm

MODEL = "claude-opus-5-5"
PRICE_IN, PRICE_OUT = 4.00, 20.00   # US$ per million tokens for Claude Opus 5.5 (Dec 2026)

SYSTEM_PROMPT = """You are an activation copilot for a B2B sales and marketing team.
For the account you are given, look at its CRM record and intent signals, then propose
the single best next action (two at most, only if clearly needed). Options:
- add_to_sequence: enroll the contact in a nurture or sales sequence
- draft_email: draft a short, specific email to the contact
- create_task: create a task that alerts the account's rep
- no action: if the signals are weak or stale, say so and propose nothing

Rules:
- Always call read_account and list_signals before proposing anything.
- Never propose draft_email or add_to_sequence when do_not_contact is TRUE or there is
  no contact email. Use create_task for the rep instead, or propose nothing.
- Never add an account to a sequence it is already in.
- Every proposal needs a one-sentence reason that cites the specific signal.
- Your proposals are reviewed by a person before anything happens.
Finish with a one-line summary of your recommendation."""

REASON = {"type": "string", "description": "One sentence citing the signal that justifies this action."}
TOOLS = [
    {"name": "read_account",
     "description": "Get the CRM record for an account: firmographics, stage, owner rep, "
                    "contact, do_not_contact flag, sequence status and recent activity.",
     "input_schema": {"type": "object", "properties": {"account_id": {"type": "string"}},
                      "required": ["account_id"]}},
    {"name": "list_signals",
     "description": "List the intent signals for an account (pricing visits, competitor "
                    "research, job changes, downloads), newest first.",
     "input_schema": {"type": "object", "properties": {"account_id": {"type": "string"}},
                      "required": ["account_id"]}},
    {"name": "draft_email",
     "description": "Propose an email to the account's contact. Needs human approval.",
     "input_schema": {"type": "object", "properties": {
         "account_id": {"type": "string"}, "subject": {"type": "string"},
         "body": {"type": "string", "description": "Under 120 words, plain text."},
         "reason": REASON}, "required": ["account_id", "subject", "body", "reason"]}},
    {"name": "add_to_sequence",
     "description": "Propose enrolling the contact in a sequence. Needs human approval.",
     "input_schema": {"type": "object", "properties": {
         "account_id": {"type": "string"},
         "sequence": {"type": "string", "enum": ["Nurture - Education", "High Intent - Demo Ask",
                                                 "Competitive Displacement", "Re-engage Stalled"]},
         "reason": REASON}, "required": ["account_id", "sequence", "reason"]}},
    {"name": "create_task",
     "description": "Propose a task alerting the account's rep. Needs human approval.",
     "input_schema": {"type": "object", "properties": {
         "account_id": {"type": "string"}, "title": {"type": "string"},
         "due_in_days": {"type": "integer"},
         "priority": {"type": "string", "enum": ["low", "medium", "high"]},
         "reason": REASON}, "required": ["account_id", "title", "priority", "reason"]}},
]
WRITE_TOOLS = {"draft_email", "add_to_sequence", "create_task"}


def _split_reason(tool_input):
    params = dict(tool_input)
    return params, params.pop("reason", "")


def run_agent(conn, client, account_id, max_turns=8):
    """Runs Claude on one account. Saves proposals and the run's cost and timing."""
    start = time.time()
    messages = [{"role": "user", "content": f"Account to review: {account_id}"}]
    proposals, tokens_in, tokens_out, tool_calls = [], 0, 0, 0
    summary, error = "", None

    for _ in range(max_turns):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
            # If a safety filter declines, the API retries on a fallback model automatically.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        tokens_in += response.usage.input_tokens
        tokens_out += response.usage.output_tokens
        # Keep the full content (including thinking blocks) so the conversation stays valid.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            error = "Model declined this request."
            break
        if response.stop_reason != "tool_use":
            summary = " ".join(b.text for b in response.content if b.type == "text").strip()
            break

        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            tool_calls += 1
            if block.name == "read_account":
                out = crm.read_account(conn, block.input.get("account_id", account_id))
            elif block.name == "list_signals":
                out = crm.list_signals(conn, block.input.get("account_id", account_id))
            elif block.name in WRITE_TOOLS:
                params, reason = _split_reason(block.input)
                proposals.append((block.name, params, reason))
                out = {"status": "queued_for_human_approval"}
            else:
                out = {"error": f"Unknown tool {block.name}"}
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": json.dumps(out, default=str)})
        messages.append({"role": "user", "content": results})
    else:
        error = "Stopped after too many steps."

    return _save(conn, account_id, "claude", proposals, tokens_in, tokens_out,
                 time.time() - start, tool_calls, summary, error)


def run_demo_agent(conn, account_id):
    """A simple rule-based stand-in so the app works before you add an API key.
    Its numbers are NOT Claude's numbers; the Metrics page marks them separately."""
    start = time.time()
    acct = crm.read_account(conn, account_id)
    sigs = crm.list_signals(conn, account_id)
    strong = [s for s in sigs if s["strength"] == "high"]
    proposals, summary = [], "Signals are weak or stale; no action."
    if strong:
        s = strong[0]
        if s["signal_type"] == "competitor_research":
            proposals.append(("create_task", {"account_id": account_id, "priority": "high",
                              "title": f"Competitive risk at {acct['name']}", "due_in_days": 2},
                              f"High-strength signal: {s['detail']}."))
        else:
            # Deliberately naive: ignores do_not_contact, so you can see the guardrail catch it.
            proposals.append(("add_to_sequence", {"account_id": account_id,
                              "sequence": "High Intent - Demo Ask"},
                              f"High-strength signal: {s['detail']}."))
        summary = f"Demo agent proposed {proposals[0][0]}."
    return _save(conn, account_id, "demo", proposals, 0, 0, time.time() - start, 2, summary, None)


def _save(conn, account_id, mode, proposals, tin, tout, secs, tool_calls, summary, error):
    cost = (tin * PRICE_IN + tout * PRICE_OUT) / 1_000_000
    run_id = crm.log_run(conn, account_id=account_id, started_at=crm.now(),
                         model=MODEL if mode == "claude" else "demo-rules", mode=mode,
                         input_tokens=tin, output_tokens=tout, cost_usd=cost,
                         seconds=round(secs, 2), tool_calls=tool_calls, summary=summary,
                         error=error)
    for action, params, reason in proposals:
        crm.log_proposal(conn, run_id, account_id, action, params, reason)
    return {"run_id": run_id, "proposals": len(proposals), "summary": summary,
            "error": error, "cost_usd": cost}
