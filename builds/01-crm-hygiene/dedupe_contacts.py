"""CRM Hygiene, step 2: find duplicate contacts.

Tier 1 (auto-merge): same normalized email. Catches case and whitespace mess.
Tier 2 (candidates, not merged yet): same account + same normalized full name,
        but emails differ or one is missing. Shown by type so we can decide the rule.

Run from the repo root:  python builds/01-crm-hygiene/dedupe_contacts.py
"""
import json
import os
from collections import defaultdict

import psycopg
from dotenv import load_dotenv

from normalize import normalize_email, email_domain
from dedupe_accounts import UnionFind, ANSWER_KEY

load_dotenv()
PERSONAL_DOMAINS = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com"}


def load_contacts():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute("SELECT id::text, account_id::text, first_name, last_name, email, "
                            "created_at, last_activity_at FROM contacts").fetchall()
    keys = ["id", "account_id", "first_name", "last_name", "email", "created_at", "last_activity_at"]
    return [dict(zip(keys, r)) for r in rows]


def full_name(c):
    n = f"{c['first_name'] or ''} {c['last_name'] or ''}".strip().lower()
    return " ".join(n.split()) or None


def email_clusters(contacts):
    """Tier 1: cluster on normalized email."""
    uf = UnionFind()
    buckets = defaultdict(list)
    for c in contacts:
        uf.find(c["id"])
        e = normalize_email(c["email"])
        if e:
            buckets[e].append(c["id"])
    for ids in buckets.values():
        for other in ids[1:]:
            uf.union(ids[0], other)
    clusters = defaultdict(list)
    for c in contacts:
        clusters[uf.find(c["id"])].append(c)
    return [sorted(cl, key=lambda c: c["created_at"]) for cl in clusters.values()]


def name_candidates(clusters):
    """Tier 2: survivors in the same account with the same full name."""
    buckets = defaultdict(list)
    for cl in clusters:
        s = cl[0]
        if s["account_id"] and full_name(s):
            buckets[(s["account_id"], full_name(s))].append(s)
    out = []
    for group in buckets.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                ea, eb = normalize_email(a["email"]), normalize_email(b["email"])
                if not ea or not eb:
                    kind = "one_email_missing"
                elif email_domain(ea) in PERSONAL_DOMAINS or email_domain(eb) in PERSONAL_DOMAINS:
                    kind = "work_vs_personal_email"
                else:
                    kind = "two_work_emails"
                out.append({"kind": kind, "a": a, "b": b})
    return out


if __name__ == "__main__":
    contacts = load_contacts()
    with open(ANSWER_KEY) as f:
        planted = json.load(f)["duplicate_contacts"]
    truth = UnionFind()
    for p in planted:
        truth.union(p["original_id"], p["duplicate_id"])
    real = lambda a, b: truth.find(a) == truth.find(b)

    clusters = email_clusters(contacts)
    auto_pairs = [(cl[0]["id"], c["id"]) for cl in clusters for c in cl[1:]]
    cluster_of = {c["id"]: i for i, cl in enumerate(clusters) for c in cl}
    caught = defaultdict(int)
    for p in planted:
        if cluster_of[p["original_id"]] == cluster_of[p["duplicate_id"]]:
            caught[p["mess"]] += 1
    by_mess = defaultdict(int)
    for p in planted:
        by_mess[p["mess"]] += 1

    print(f"Contacts scanned: {len(contacts)}  |  planted duplicates: {len(planted)}\n")
    print("TIER 1  Auto-merge (same normalized email)")
    print(f"  pairs merged:  {len(auto_pairs)}")
    print(f"  precision:     {sum(real(*p) for p in auto_pairs) / len(auto_pairs):.0%}")
    print("  caught by mess type:")
    for m in sorted(by_mess):
        print(f"    {m:<18} {caught[m]:>3} of {by_mess[m]}")

    cands = name_candidates(clusters)
    print("\nTIER 2  Candidates (same account + same name, NOT merged yet)")
    by_kind = defaultdict(lambda: [0, 0])
    for c in cands:
        by_kind[c["kind"]][1] += 1
        by_kind[c["kind"]][0] += real(c["a"]["id"], c["b"]["id"])
    for k, (r, n) in sorted(by_kind.items()):
        print(f"  {k:<24} {n:>3} candidates, {r} real dupes ({r / n:.0%})")
    total_caught = sum(caught.values()) + sum(r for r, _ in by_kind.values())
    print(f"\nRecall if all candidates were merged: {total_caught / len(planted):.0%}")
