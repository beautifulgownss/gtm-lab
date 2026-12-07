"""Seed the GTM Lab sandbox with realistic, deliberately messy CRM and product data.

Run from the repo root:  python sandbox/seed.py
Safe to re-run: it wipes all tables first. Same seed = same data every time.
Writes sandbox/answer_key.json so later builds can measure how much mess they catch.
"""
import json
import os
import random
import re
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
from dotenv import load_dotenv
from faker import Faker
from psycopg.types.json import Jsonb

load_dotenv()
SEED = 42
fake = Faker("en_US")
Faker.seed(SEED)
random.seed(SEED)
NOW = datetime.now(timezone.utc)

# ---- Volumes ----
N_ACCOUNTS = 500
N_DUP_ACCOUNTS = 40
N_REBRANDS = 5
N_CONTACTS = 2000
N_DUP_CONTACTS = 100
N_ORPHANS = 150
N_STALE = 200
N_OPPS = 300
N_WORKSPACES = 150

INDUSTRIES = ["Software", "Fintech", "Healthcare", "Retail", "Manufacturing",
              "Logistics", "Media", "Education", "Real Estate", "Professional Services"]
TECH = ["Salesforce", "HubSpot", "Marketo", "Segment", "Snowflake", "Slack",
        "Zendesk", "Intercom", "Stripe", "Shopify", "AWS", "Gong", "Outreach"]
OWNERS = ["Alex Rivera", "Jordan Lee", "Sam Patel", "Taylor Brooks", "Morgan Chen"]
STATES = ["GA", "NY", "CA", "TX", "IL", "MA", "WA", "CO", "FL", "NC"]
ROLES = [  # (title, seniority, department)
    ("CEO", "C-Suite", "Executive"), ("CRO", "C-Suite", "Sales"), ("CMO", "C-Suite", "Marketing"),
    ("VP of Sales", "VP", "Sales"), ("VP of Marketing", "VP", "Marketing"),
    ("VP of Revenue Operations", "VP", "Operations"), ("Director of Demand Gen", "Director", "Marketing"),
    ("Director of Sales Ops", "Director", "Operations"), ("Head of Growth", "Director", "Marketing"),
    ("Sales Manager", "Manager", "Sales"), ("Marketing Ops Manager", "Manager", "Marketing"),
    ("RevOps Manager", "Manager", "Operations"), ("Account Executive", "IC", "Sales"),
    ("SDR", "IC", "Sales"), ("Marketing Specialist", "IC", "Marketing"),
    ("Data Analyst", "IC", "Operations"), ("Software Engineer", "IC", "Engineering"),
]
EVENTS = ["login", "project_created", "invite_sent", "integration_connected",
          "report_exported", "billing_viewed", "seat_added", "api_key_created"]
SUFFIXES = r"\b(inc|llc|ltd|group|plc|and sons|corp|co)\b"


def ago(min_days, max_days):
    return NOW - timedelta(days=random.uniform(min_days, max_days))


def make_domain(name, used):
    base = re.sub(SUFFIXES, "", name.lower())
    base = re.sub(r"[^a-z0-9]", "", base)[:20] or "company"
    domain, n = f"{base}.com", 2
    while domain in used:
        domain, n = f"{base}{n}.com", n + 1
    used.add(domain)
    return domain


def email_for(first, last, domain):
    clean = lambda s: re.sub(r"[^a-z]", "", s.lower())
    return f"{clean(first)}.{clean(last)}@{domain}"


# Hidden "true ICP": the pattern closed-won deals follow. Build 3 should rediscover it.
def win_probability(acct):
    p = 0.15
    if acct["industry"] in ("Software", "Fintech"):
        p += 0.25
    if 100 <= acct["employee_count"] <= 2000:
        p += 0.20
    if "Salesforce" in acct["tech_stack"]:
        p += 0.15
    return min(p, 0.85)


# ---------------- Accounts ----------------
used_domains = set()
accounts = []
for _ in range(N_ACCOUNTS):
    name = fake.company()
    emp = random.choice([random.randint(5, 99), random.randint(100, 2000), random.randint(2001, 20000)])
    accounts.append({
        "id": uuid.uuid4(), "name": name, "domain": make_domain(name, used_domains),
        "industry": random.choice(INDUSTRIES), "employee_count": emp,
        "annual_revenue": emp * random.randint(80_000, 250_000),
        "country": "US", "state": random.choice(STATES),
        "tech_stack": random.sample(TECH, random.randint(2, 6)),
        "owner": random.choice(OWNERS), "created_at": ago(400, 1500),
    })

# Planted duplicate accounts
NAME_MESS = {
    "uppercase": lambda n: n.upper(),
    "lowercase": lambda n: n.lower(),
    "add_inc": lambda n: f"{n}, Inc.",
    "add_the": lambda n: f"The {n}",
    "strip_punct": lambda n: re.sub(r"[^\w\s]", "", n),
    "extra_space": lambda n: f"  {n} ",
}
DOMAIN_MESS = {
    "www": lambda d: f"www.{d}",
    "https": lambda d: f"https://{d}",
    "https_www_slash": lambda d: f"https://www.{d}/",
    "uppercase": lambda d: d.upper(),
    "missing": lambda d: None,
}
dup_accounts_key = []
for orig in random.sample(accounts, N_DUP_ACCOUNTS):
    nm, dm = random.choice(list(NAME_MESS)), random.choice(list(DOMAIN_MESS))
    dup = {**orig, "id": uuid.uuid4(), "name": NAME_MESS[nm](orig["name"]),
           "domain": DOMAIN_MESS[dm](orig["domain"]), "owner": random.choice(OWNERS),
           "created_at": ago(30, 399)}
    accounts.append(dup)
    dup_accounts_key.append({"original_id": str(orig["id"]), "duplicate_id": str(dup["id"]),
                             "name_mess": nm, "domain_mess": dm})
# Planted rebrand duplicates: same company, same firmographics, new top-level domain
# (acme.com -> acme.io). Tests that dedupe doesn't throw these away as "different domains".
dup_ids = {p["original_id"] for p in dup_accounts_key}
for orig in random.sample([a for a in accounts[:N_ACCOUNTS] if str(a["id"]) not in dup_ids], N_REBRANDS):
    tld = random.choice([".io", ".co", ".ai", ".app"])
    dup = {**orig, "id": uuid.uuid4(), "domain": orig["domain"].rsplit(".", 1)[0] + tld,
           "owner": random.choice(OWNERS), "created_at": ago(30, 399)}
    accounts.append(dup)
    dup_accounts_key.append({"original_id": str(orig["id"]), "duplicate_id": str(dup["id"]),
                             "name_mess": "none", "domain_mess": f"rebrand_{tld[1:]}"})
clean_accounts = accounts[:N_ACCOUNTS]

# ---------------- Contacts ----------------
contacts = []
for _ in range(N_CONTACTS):
    acct = random.choice(clean_accounts)
    first, last = fake.first_name(), fake.last_name()
    title, seniority, dept = random.choice(ROLES)
    contacts.append({
        "id": uuid.uuid4(), "account_id": acct["id"], "first_name": first, "last_name": last,
        "email": email_for(first, last, acct["domain"]), "title": title, "seniority": seniority,
        "department": dept, "linkedin_url": f"https://linkedin.com/in/{first.lower()}{last.lower()}{random.randint(1, 999)}",
        "last_activity_at": ago(1, 180), "created_at": ago(30, 900),
    })

# Planted stale contacts (no activity in 18 to 36 months)
stale = random.sample(contacts, N_STALE)
for c in stale:
    c["last_activity_at"] = ago(540, 1100)

# Planted orphans (account link lost, but email domain still points to the right account)
orphans = random.sample(contacts, N_ORPHANS)
orphans_key = []
for c in orphans:
    orphans_key.append({"contact_id": str(c["id"]), "true_account_id": str(c["account_id"])})
    c["account_id"] = None

# Planted duplicate contacts
CONTACT_MESS = ["email_uppercase", "email_whitespace", "no_email", "personal_email"]
orphan_ids = {c["id"] for c in orphans}
dup_contacts_key = []
for orig in random.sample([c for c in contacts if c["id"] not in orphan_ids], N_DUP_CONTACTS):
    mess = random.choice(CONTACT_MESS)
    dup = {**orig, "id": uuid.uuid4(), "created_at": ago(1, 29), "last_activity_at": ago(1, 29)}
    if mess == "email_uppercase":
        dup["email"] = orig["email"].upper()
    elif mess == "email_whitespace":
        dup["email"] = f" {orig['email']} "
    elif mess == "no_email":
        dup["email"] = None
    else:
        dup["email"] = email_for(orig["first_name"], orig["last_name"], "gmail.com")
    contacts.append(dup)
    dup_contacts_key.append({"original_id": str(orig["id"]), "duplicate_id": str(dup["id"]), "mess": mess})

# ---------------- Opportunities ----------------
OPEN_STAGES = ["Prospecting", "Discovery", "Proposal", "Negotiation"]
SOURCES = ["Inbound", "Outbound", "Partner", "PLG", "Event"]
opps = []
for _ in range(N_OPPS):
    acct = random.choice(clean_accounts)
    closed = random.random() < 0.6
    won = closed and random.random() < win_probability(acct)
    stage = ("Closed Won" if won else "Closed Lost") if closed else random.choice(OPEN_STAGES)
    created = ago(30, 700)
    close_date = (created + timedelta(days=random.randint(20, 150))).date() if closed \
        else (NOW + timedelta(days=random.randint(10, 120))).date()
    opps.append({
        "id": uuid.uuid4(), "account_id": acct["id"], "name": f"{acct['name']} - {random.choice(['New Business', 'Expansion', 'Renewal'])}",
        "stage": stage, "amount": round(random.uniform(5_000, 250_000), 2), "source": random.choice(SOURCES),
        "is_closed": closed, "is_won": won, "close_date": close_date, "created_at": created,
    })

# ---------------- Workspaces (product side) ----------------
workspaces, workspaces_key = [], []
for acct in random.sample(clean_accounts, N_WORKSPACES):
    personal = random.random() < 0.10
    linked = (not personal) and random.random() < 0.40  # most product signups are NOT linked to CRM yet
    ws = {
        "id": uuid.uuid4(), "account_id": acct["id"] if linked else None,
        "name": f"{acct['name'].split()[0]} workspace",
        "signup_domain": "gmail.com" if personal else acct["domain"],
        "plan": random.choices(["free", "pro", "team", "enterprise"], [50, 25, 18, 7])[0],
        "seats": random.randint(1, 60), "created_at": ago(5, 365),
    }
    workspaces.append(ws)
    workspaces_key.append({"workspace_id": str(ws["id"]), "true_account_id": str(acct["id"]),
                           "linked_in_crm": linked, "personal_email_signup": personal})

# ---------------- Product events ----------------
events = []
for ws in workspaces:
    users = [f"{fake.first_name().lower()}@{ws['signup_domain']}" for _ in range(min(ws["seats"], 8))]
    for u in users:
        events.append((ws["id"], u, "signup", Jsonb({}), ws["created_at"]))
    activity = random.choice(["low", "medium", "high"])
    for _ in range({"low": 10, "medium": 60, "high": 200}[activity]):
        when = max(ws["created_at"], ago(0, 90))
        events.append((ws["id"], random.choice(users), random.choice(EVENTS),
                       Jsonb({"source": random.choice(["web", "api", "mobile"])}), when))

# ---------------- Write to Postgres ----------------
def insert(cur, table, rows):
    cols = list(rows[0].keys())
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
    cur.executemany(sql, [tuple(r[c] for c in cols) for r in rows])


with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
    cur.execute("TRUNCATE product_events, workspaces, opportunities, contacts, accounts RESTART IDENTITY CASCADE")
    insert(cur, "accounts", accounts)
    insert(cur, "contacts", contacts)
    insert(cur, "opportunities", opps)
    insert(cur, "workspaces", workspaces)
    cur.executemany("INSERT INTO product_events (workspace_id, user_email, event_name, properties, occurred_at) "
                    "VALUES (%s, %s, %s, %s, %s)", events)

answer_key = {
    "seed": SEED,
    "duplicate_accounts": dup_accounts_key,
    "duplicate_contacts": dup_contacts_key,
    "orphan_contacts": orphans_key,
    "stale_contact_ids": [str(c["id"]) for c in stale],
    "workspaces": workspaces_key,
    "hidden_icp": "Software or Fintech, 100 to 2000 employees, uses Salesforce",
}
with open(os.path.join(os.path.dirname(__file__), "answer_key.json"), "w") as f:
    json.dump(answer_key, f, indent=2)

print(f"accounts:       {len(accounts)}  ({N_DUP_ACCOUNTS} planted duplicates, {N_REBRANDS} rebrands)")
print(f"contacts:       {len(contacts)}  ({N_DUP_CONTACTS} duplicates, {N_ORPHANS} orphans, {N_STALE} stale)")
print(f"opportunities:  {len(opps)}  ({sum(o['is_won'] for o in opps)} closed-won)")
print(f"workspaces:     {len(workspaces)}  ({sum(1 for w in workspaces if w['account_id'] is None)} not linked to CRM)")
print(f"product_events: {len(events)}")
print("answer key written to sandbox/answer_key.json")
