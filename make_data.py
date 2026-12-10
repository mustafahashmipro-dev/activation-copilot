"""Generates the 50 fake accounts and their intent signals (synthetic data only).

Run once:  python make_data.py
It writes data/accounts.csv and data/signals.csv. The files are already included,
so you only need this if you want a fresh or bigger dataset.
"""
import csv
import random
from datetime import date, timedelta

random.seed(42)

NAMES = ["Acme", "Globex", "Initech", "Umbrella", "Hooli", "Vandelay", "Stark", "Wayne", "Wonka",
         "Cyberdyne", "Soylent", "Tyrell", "Massive", "Pied Piper", "Aperture", "Black Mesa",
         "Oscorp", "Gringotts", "Dunder", "Prestige", "Monarch", "Nakatomi", "Virtucon", "Zorg",
         "Bluth"]
SUFFIX = ["Analytics", "Labs", "Systems", "Health", "Logistics"]
INDUSTRIES = ["SaaS", "Healthcare", "Retail", "Manufacturing", "Financial Services", "Logistics"]
STAGES = ["Prospect", "Prospect", "Engaged", "Opportunity", "Customer"]
REPS = ["Priya Shah", "Marcus Lee", "Dana Ortiz", "Sam Okafor"]
FIRST = ["Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn", "Reese"]
LAST = ["Nguyen", "Patel", "Garcia", "Kim", "Johnson", "Okoro", "Silva", "Cohen", "Haddad", "Brown"]
TITLES = ["VP Marketing", "Director of Demand Gen", "CMO", "Head of Sales Ops", "RevOps Manager"]
SIGNALS = [
    ("pricing_page_visit", "Visited the pricing page {n} times this week"),
    ("competitor_research", "Researching competitor '{c}' on review sites"),
    ("job_change", "New {t} joined in the last 30 days"),
    ("content_download", "Downloaded the '{w}' whitepaper"),
    ("webinar_attended", "Attended the '{w}' webinar"),
    ("hiring_surge", "Posted {n} open sales/marketing roles"),
    ("intent_surge", "Intent score jumped on topic '{k}'"),
]
COMPETITORS = ["Demandbase", "ZoomInfo", "Bombora", "Clearbit"]
WHITEPAPERS = ["ABM Playbook 2026", "AI Agents for Pipeline", "Intent Data 101"]
KEYWORDS = ["account-based marketing", "predictive analytics", "sales intelligence"]

today = date(2026, 12, 10)
accounts, signals = [], []
for i in range(50):
    acct_id = f"A{i + 1:03d}"
    name = f"{NAMES[i % len(NAMES)]} {SUFFIX[i // len(NAMES) % len(SUFFIX)]}"
    has_contact = random.random() > 0.08          # ~8% missing contact = data-quality trap
    accounts.append({
        "account_id": acct_id,
        "name": name,
        "industry": random.choice(INDUSTRIES),
        "employees": random.choice([80, 250, 600, 1200, 4000, 12000]),
        "stage": random.choice(STAGES),
        "owner_rep": random.choice(REPS),
        "contact_name": f"{random.choice(FIRST)} {random.choice(LAST)}" if has_contact else "",
        "contact_title": random.choice(TITLES) if has_contact else "",
        "contact_email": f"contact@{name.lower().replace(' ', '')}.example" if has_contact else "",
        "do_not_contact": "TRUE" if random.random() < 0.12 else "FALSE",   # guardrail trap
        "in_sequence": "TRUE" if random.random() < 0.15 else "FALSE",
        "last_activity": (today - timedelta(days=random.randint(1, 120))).isoformat(),
    })
    for _ in range(random.randint(0, 4)):
        stype, tmpl = random.choice(SIGNALS)
        signals.append({
            "account_id": acct_id,
            "signal_type": stype,
            "detail": tmpl.format(n=random.randint(2, 9), c=random.choice(COMPETITORS),
                                  t=random.choice(TITLES), w=random.choice(WHITEPAPERS),
                                  k=random.choice(KEYWORDS)),
            "strength": random.choice(["low", "medium", "high"]),
            "date": (today - timedelta(days=random.randint(0, 30))).isoformat(),
        })

for path, rows in [("data/accounts.csv", accounts), ("data/signals.csv", signals)]:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
print(f"Wrote {len(accounts)} accounts and {len(signals)} signals.")
