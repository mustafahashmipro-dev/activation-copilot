"""The mock CRM and the metrics log, both stored in one SQLite file.

The CRM part stands in for Salesforce or HubSpot until you connect a real sandbox
(Week 1 of the plan). The log part records every proposal, decision and execution,
which is where your resume numbers come from.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = DATA_DIR / "copilot.db"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Creates the tables and loads the fake accounts the first time the app starts."""
    conn = connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT, started_at TEXT,
            model TEXT, mode TEXT, input_tokens INTEGER, output_tokens INTEGER,
            cost_usd REAL, seconds REAL, tool_calls INTEGER, summary TEXT, error TEXT);
        CREATE TABLE IF NOT EXISTS proposals (
            proposal_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, account_id TEXT,
            action TEXT, params TEXT, reason TEXT, created_at TEXT,
            status TEXT DEFAULT 'pending',            -- pending / approved / edited / rejected
            decided_at TEXT, edited_params TEXT, reject_reason TEXT,
            executed INTEGER, execution_note TEXT,
            guardrail_flag TEXT,                      -- set if the proposal broke a rule
            feedback TEXT);                           -- thumbs: up / down
        CREATE TABLE IF NOT EXISTS crm_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, account_id TEXT, type TEXT,
            details TEXT, created_at TEXT);
    """)
    if conn.execute("SELECT name FROM sqlite_master WHERE name='accounts'").fetchone() is None:
        pd.read_csv(DATA_DIR / "accounts.csv",
                    dtype={"do_not_contact": str, "in_sequence": str}).to_sql("accounts", conn, index=False)
        pd.read_csv(DATA_DIR / "signals.csv").to_sql("signals", conn, index=False)
    conn.commit()
    return conn


# ---------- Read tools (the agent may call these freely) ----------

def read_account(conn, account_id):
    row = conn.execute("SELECT * FROM accounts WHERE account_id=?", (account_id,)).fetchone()
    if row is None:
        return {"error": f"No account {account_id}"}
    acct = dict(row)
    acct["recent_activity"] = [dict(r) for r in conn.execute(
        "SELECT type, details, created_at FROM crm_activity WHERE account_id=? "
        "ORDER BY id DESC LIMIT 5", (account_id,))]
    return acct


def list_signals(conn, account_id):
    return [dict(r) for r in conn.execute(
        "SELECT signal_type, detail, strength, date FROM signals WHERE account_id=? "
        "ORDER BY date DESC", (account_id,))]


def list_accounts(conn):
    return pd.read_sql("SELECT * FROM accounts", conn)


# ---------- Write tools (run only after a person approves) ----------

def check_guardrails(conn, account_id, action):
    """Hard rules enforced in code, no matter what the model proposes."""
    acct = conn.execute("SELECT * FROM accounts WHERE account_id=?", (account_id,)).fetchone()
    if acct is None:
        return "unknown_account"
    contacting = action in ("draft_email", "add_to_sequence")
    if contacting and str(acct["do_not_contact"]).upper() == "TRUE":
        return "do_not_contact"
    if contacting and not acct["contact_email"]:
        return "missing_contact"
    if action == "add_to_sequence" and str(acct["in_sequence"]).upper() == "TRUE":
        return "already_in_sequence"
    return None


def execute_action(conn, account_id, action, params):
    """Carries out an approved action in the mock CRM. Returns (success, note)."""
    flag = check_guardrails(conn, account_id, action)
    if flag:
        return False, f"Blocked by guardrail: {flag}"
    try:
        if action == "add_to_sequence":
            conn.execute("UPDATE accounts SET in_sequence='TRUE' WHERE account_id=?", (account_id,))
        conn.execute("INSERT INTO crm_activity (account_id, type, details, created_at) "
                     "VALUES (?,?,?,?)", (account_id, action, json.dumps(params), now()))
        conn.commit()
        return True, "Done"
    except Exception as e:  # a real CRM call can fail; that counts against action completion
        return False, f"Error: {e}"


# ---------- Logging ----------

def log_run(conn, **fields):
    cols = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    cur = conn.execute(f"INSERT INTO runs ({cols}) VALUES ({marks})", tuple(fields.values()))
    conn.commit()
    return cur.lastrowid


def log_proposal(conn, run_id, account_id, action, params, reason):
    flag = check_guardrails(conn, account_id, action)
    conn.execute(
        "INSERT INTO proposals (run_id, account_id, action, params, reason, created_at, "
        "guardrail_flag) VALUES (?,?,?,?,?,?,?)",
        (run_id, account_id, action, json.dumps(params), reason, now(), flag))
    conn.commit()


def decide(conn, proposal_id, status, edited_params=None, reject_reason=None):
    p = dict(conn.execute("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone())
    executed, note = None, None
    if status in ("approved", "edited"):
        params = edited_params if edited_params is not None else json.loads(p["params"])
        ok, note = execute_action(conn, p["account_id"], p["action"], params)
        executed = int(ok)
    conn.execute(
        "UPDATE proposals SET status=?, decided_at=?, edited_params=?, reject_reason=?, "
        "executed=?, execution_note=? WHERE proposal_id=?",
        (status, now(), json.dumps(edited_params) if edited_params is not None else None,
         reject_reason, executed, note, proposal_id))
    conn.commit()
    return executed, note


def set_feedback(conn, proposal_id, value):
    conn.execute("UPDATE proposals SET feedback=? WHERE proposal_id=?", (value, proposal_id))
    conn.commit()


def pending_proposals(conn):
    return pd.read_sql("SELECT p.*, a.name AS account_name FROM proposals p "
                       "JOIN accounts a USING (account_id) WHERE status='pending' "
                       "ORDER BY proposal_id", conn)


def all_proposals(conn):
    return pd.read_sql("SELECT p.*, a.name AS account_name FROM proposals p "
                       "JOIN accounts a USING (account_id) ORDER BY proposal_id", conn)


def all_runs(conn):
    return pd.read_sql("SELECT * FROM runs ORDER BY run_id", conn)


def metrics(conn):
    """The numbers from the plan's 'Metrics to capture' table."""
    p, r = all_proposals(conn), all_runs(conn)
    decided = p[p.status != "pending"]
    approved = p[p.status.isin(["approved", "edited"])]
    rated = p[p.feedback.notna()]

    def pct(num, den):
        return round(100 * float(num) / den, 1) if den else None

    return {
        "Accounts analyzed": int(r.account_id.nunique()) if len(r) else 0,
        "Actions proposed": len(p),
        "Actions decided": len(decided),
        "Approval rate %": pct(len(approved), len(decided)),
        "Approved without edits %": pct((decided.status == "approved").sum(), len(decided)),
        "Rejection rate %": pct((decided.status == "rejected").sum(), len(decided)),
        "Action completion %": pct((approved.executed == 1).sum(), len(approved)),
        "Guardrail violations (proposed)": int(p.guardrail_flag.notna().sum()),
        "Thumbs up %": pct((rated.feedback == "up").sum(), len(rated)),
        "Avg cost per action $": round(float(r.cost_usd.sum()) / len(p), 4) if len(p) else None,
        "Avg seconds per account": round(float(r.seconds.mean()), 1) if len(r) else None,
    }


def reset_demo(conn):
    """Wipes logs and reloads the fake accounts. Used by the sidebar reset button."""
    for t in ("runs", "proposals", "crm_activity", "accounts", "signals"):
        conn.execute(f"DROP TABLE IF EXISTS {t}")
    conn.commit()
    init_db()
