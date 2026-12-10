# Agentic Activation Copilot (Build 1 starter)

An AI agent that reads intent signals on accounts in a CRM, proposes the next best action
(add to a sequence, draft an email, or alert the rep), and carries it out **only after a
person approves**. Every proposal and decision is logged, so the app produces the numbers
for your write-up: approval rate, approval without edits, action completion, guardrail
violations, thumbs up/down, and cost per action.

All data is synthetic: 50 fake accounts and 109 fake intent signals.

---

## What each file does

| File | In plain English |
|---|---|
| `app.py` | The web page. Three tabs: **Run agent**, **Review queue** (Approve / Edit / Reject, 👍 / 👎) and **Metrics** (numbers plus CSV downloads). |
| `agent.py` | The agent. Sends each account to Claude with five tools: `read_account`, `list_signals`, `draft_email`, `add_to_sequence`, `create_task`. The first two run right away. The last three are only *proposed*; nothing happens until you approve. The system prompt (the agent's instructions) is at the top of this file, and it's the main thing you'll tune in Week 5. |
| `crm.py` | A pretend CRM plus the log, in one small database file. It also enforces hard guardrails in code: no contacting do-not-contact accounts or accounts with no email, and no double-enrolling in a sequence. |
| `data/accounts.csv`, `data/signals.csv` | The fake accounts and signals. Open them in Excel or Google Sheets to see what the agent sees. About 1 in 8 accounts is marked do-not-contact, and a few have no contact. Those are deliberate traps. |
| `make_data.py` | Re-creates the fake data. You don't need to run it. |
| `requirements.txt` | The Python packages Streamlit installs for you. |
| `secrets.example.toml` | Shows the format for your API key. The real key goes in Streamlit's Secrets box, **never in a file on GitHub**. |

**Demo mode:** before you add an API key, the app still works with a simple rule-based
stand-in so you can click around. A yellow banner tells you when you're in demo mode.
Press **Reset demo data** in the sidebar before a real Claude session so demo numbers
don't mix with Claude's.

---

## Deploy it tonight (about 20 minutes, no coding)

### Step 1: Get a Claude API key (5 min)
1. Go to **platform.claude.com** and sign in or create an account. This is separate from your claude.ai subscription.
2. Add a payment method under **Billing** and buy a small amount of credit (US$5 is plenty to start).
3. Under **Billing → Limits**, set a monthly spend limit (for example US$20) so there are no surprises.
4. Go to **API keys → Create key**, name it `activation-copilot`, and copy it. It starts with `sk-ant-`. Keep it somewhere private; you'll paste it in Step 3.

### Step 2: Put the files on GitHub (5 min)
1. Sign in at **github.com** (create a free account if needed).
2. Click the **+** at the top right → **New repository**.
3. Name it `activation-copilot`, choose **Public**, tick **Add a README file**, and click **Create repository**.
4. On the new repository page, click **Add file → Upload files**.
5. Unzip `agent-copilot-starter.zip` on your computer, open the folder, select **everything inside it** (including the `data` folder), and drag it all onto the GitHub page.
6. Check that `data/accounts.csv` and `data/signals.csv` appear in the list, then click **Commit changes**. GitHub will ask whether to replace its README with this one; say yes.

> On a Mac, the hidden `.gitignore` file may not show up when you drag. That's fine; it's optional.

### Step 3: Deploy on Streamlit Community Cloud (5 min)
1. Go to **share.streamlit.io** and sign in. If asked, click **Connect GitHub** and allow access.
2. Click **Create app** (top right) → **Deploy a public app from GitHub**.
3. Fill in:
   - **Repository:** `your-github-name/activation-copilot`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** pick something memorable, like `activation-copilot-yourname`
4. Click **Advanced settings**. In the **Secrets** box, paste this line with your real key:
   ```
   ANTHROPIC_API_KEY = "sk-ant-your-key-here"
   ```
   Click **Save**.
5. Click **Deploy**. The first build takes 2–3 minutes. When it finishes, the sidebar should say **Connected to Claude**.

Forgot the key, or need to change it later? Open the app, click **⋮ (Manage app) → Settings → Secrets**, paste it, and save. The app restarts by itself.

### Step 4: Try it (5 min)
1. **Run agent** tab: keep the three default accounts selected and click **Run agent**. Each account takes 10–40 seconds.
2. **Review queue** tab: read each proposal and its reason. Approve, edit the details then approve, or reject. Click 👍 or 👎 to rate it.
3. **Metrics** tab: see your numbers update. Click **Download decision log (CSV)**.

Each account costs roughly US$0.02–0.10 in API usage.

---

## Important things to know

- **Save your logs.** Streamlit Community Cloud can wipe the app's database when it restarts or goes to sleep. After each session, download both CSVs from the Metrics tab and paste them into a Google Sheet. That sheet is your evidence.
- **Updating the app.** Edit a file on GitHub (pencil icon → change → **Commit changes**), and the live app updates within a minute.
- **Model.** The app uses Claude Opus 5.5 (`claude-opus-5-5`), set at the top of `agent.py`. If Claude's safety filter ever declines a request, the API automatically retries on a fallback model.
- **Never** paste your API key into any file in the repository. If you do by accident, delete the key in the Claude Console right away and create a new one.

---

## How this maps to the plan's metrics

| Plan metric | Where it comes from in this app |
|---|---|
| Approval-without-edit rate | Metrics → *Approved without edits %* (approved unchanged ÷ all decided) |
| Action completion | Metrics → *Action completion %* (approved actions that ran in the CRM without being blocked or erroring) |
| Guardrail violations | Metrics → *Guardrail violations (proposed)*: times the agent proposed contacting a do-not-contact or no-email account, or re-enrolling. Target: 0 after your Week 5 fixes. The code blocks these regardless. |
| Cost per action | Metrics → *Avg cost per action $* (token usage × Opus 5.5 list price). Cross-check it against the Claude Console usage page. |
| Time per account | Metrics → *Avg seconds per account* for the agent. Time yourself doing 10 accounts by hand to compare. |
| Correct-action rate | Not in the app yet. This comes from the Week 4 eval set (150–200 scenarios in a sheet, run with promptfoo). |

## Next steps (Weeks 1–5)

1. **Week 1:** swap the pretend CRM for a Salesforce Developer Edition or HubSpot sandbox. Only the functions in `crm.py` need to change; ask Claude Code to do it.
2. **Week 4:** build the eval set and run the baseline.
3. **Week 5:** tune the system prompt in `agent.py` against your top failure types, re-run, and record before/after.

## Run it on your own computer (optional)

```bash
pip install -r requirements.txt
mkdir -p .streamlit && cp secrets.example.toml .streamlit/secrets.toml   # then paste your key into it
streamlit run app.py
```
