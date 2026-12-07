"""CRM Hygiene, step 1: find duplicate accounts.

Decision 002: two tiers.
  - AUTO-MERGE:   same normalized domain. A domain is a strong identifier.
  - HUMAN REVIEW: same normalized name but not the same domain. Names collide
                  ("Davis PLC" vs "Davis and Sons"), so a person decides.
Review items are labeled by risk:
  - domain_missing:  one side has no domain, so the name is the only evidence (likely a dupe)
  - domain_conflict: both have domains and they differ (likely different companies)

Decision 003: domain_conflict items need corroboration before a human sees them.
  Signals: same state, same industry, employee count within 25%.
  Queue only if at least 2 of 3 signals agree. The rest are logged as rejected.

Run from the repo root:  python builds/01-crm-hygiene/dedupe_accounts.py
Writes builds/01-crm-hygiene/output/auto_merge.csv and review_queue.csv
"""
import csv
import json
import os
from collections import defaultdict

import psycopg
from dotenv import load_dotenv

from normalize import normalize_company_name, normalize_domain

load_dotenv()
HERE = os.path.dirname(__file__)
ANSWER_KEY = os.path.join(HERE, "..", "..", "sandbox", "answer_key.json")
OUT = os.path.join(HERE, "output")
MIN_SIGNALS = 2       # of 3 corroborating signals needed to queue a domain_conflict
SIZE_TOLERANCE = 0.25  # employee counts within 25% count as "same size"


class UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def load_accounts():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute("SELECT id::text, name, domain, created_at, state, industry, employee_count "
                            "FROM accounts").fetchall()
    return [{"id": r[0], "name": r[1], "domain": r[2], "created_at": r[3],
             "state": r[4], "industry": r[5], "employee_count": r[6]} for r in rows]


def corroboration(a, b):
    """Which firmographic signals agree between two accounts."""
    signals = []
    if a["state"] and a["state"] == b["state"]:
        signals.append("state")
    if a["industry"] and a["industry"] == b["industry"]:
        signals.append("industry")
    ea, eb = a["employee_count"], b["employee_count"]
    if ea and eb and abs(ea - eb) / max(ea, eb) <= SIZE_TOLERANCE:
        signals.append("size")
    return signals


def auto_merge_clusters(accounts):
    """Tier 1: cluster on normalized domain only."""
    uf = UnionFind()
    buckets = defaultdict(list)
    for a in accounts:
        uf.find(a["id"])
        d = normalize_domain(a["domain"])
        if d:
            buckets[d].append(a["id"])
    for ids in buckets.values():
        for other in ids[1:]:
            uf.union(ids[0], other)
    clusters = defaultdict(list)
    for a in accounts:
        clusters[uf.find(a["id"])].append(a)
    return [sorted(c, key=lambda a: a["created_at"]) for c in clusters.values()]


def review_queue(clusters):
    """Tier 2: clusters whose survivors share a normalized name.
    Returns (queued, rejected). domain_conflict items must pass corroboration to be queued.
    """
    by_name = defaultdict(list)
    for c in clusters:
        survivor = c[0]
        names = {normalize_company_name(a["name"]) for a in c} - {None}
        for n in names:
            by_name[n].append(survivor)
    queued, rejected = [], []
    for name, survivors in by_name.items():
        for i in range(len(survivors)):
            for j in range(i + 1, len(survivors)):
                a, b = survivors[i], survivors[j]
                da, db = normalize_domain(a["domain"]), normalize_domain(b["domain"])
                risk = "domain_conflict" if da and db and da != db else "domain_missing"
                signals = corroboration(a, b)
                item = {"risk": risk, "matched_name": name, "a": a, "b": b, "signals": signals}
                if risk == "domain_conflict" and len(signals) < MIN_SIGNALS:
                    rejected.append(item)
                else:
                    queued.append(item)
    queued.sort(key=lambda x: (x["risk"] != "domain_missing", -len(x["signals"])))
    return queued, rejected


def write_outputs(clusters, items):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "auto_merge.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["survivor_id", "survivor_name", "duplicate_id", "duplicate_name", "domain"])
        for c in clusters:
            for dup in c[1:]:
                w.writerow([c[0]["id"], c[0]["name"], dup["id"], dup["name"], normalize_domain(dup["domain"])])
    with open(os.path.join(OUT, "review_queue.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["risk", "signals", "matched_name", "a_id", "a_name", "a_domain",
                    "b_id", "b_name", "b_domain", "decision"])
        for it in items:
            a, b = it["a"], it["b"]
            w.writerow([it["risk"], "+".join(it["signals"]), it["matched_name"], a["id"], a["name"],
                        a["domain"], b["id"], b["name"], b["domain"], ""])


def evaluate(clusters, items):
    with open(ANSWER_KEY) as f:
        planted = json.load(f)["duplicate_accounts"]
    truth = UnionFind()
    for p in planted:
        truth.union(p["original_id"], p["duplicate_id"])
    is_real = lambda x, y: truth.find(x) == truth.find(y)

    auto_pairs = [(c[0]["id"], d["id"]) for c in clusters for d in c[1:]]
    auto_correct = sum(is_real(*p) for p in auto_pairs)

    cluster_of = {a["id"]: i for i, c in enumerate(clusters) for a in c}
    review_ids = {(it["a"]["id"], it["b"]["id"]) for it in items}
    caught_auto = caught_review = 0
    for p in planted:
        o, d = p["original_id"], p["duplicate_id"]
        if cluster_of[o] == cluster_of[d]:
            caught_auto += 1
        else:
            so, sd = clusters[cluster_of[o]][0]["id"], clusters[cluster_of[d]][0]["id"]
            if (so, sd) in review_ids or (sd, so) in review_ids:
                caught_review += 1

    by_risk = defaultdict(lambda: [0, 0])  # risk -> [real, total]
    for it in items:
        by_risk[it["risk"]][1] += 1
        by_risk[it["risk"]][0] += is_real(it["a"]["id"], it["b"]["id"])
    return len(planted), auto_pairs, auto_correct, caught_auto, caught_review, by_risk


if __name__ == "__main__":
    accounts = load_accounts()
    clusters = auto_merge_clusters(accounts)
    items, rejected = review_queue(clusters)
    write_outputs(clusters, items)
    total, auto_pairs, auto_correct, caught_auto, caught_review, by_risk = evaluate(clusters, items)
    truth_key = json.load(open(ANSWER_KEY))["duplicate_accounts"]
    truth = UnionFind()
    for p in truth_key:
        truth.union(p["original_id"], p["duplicate_id"])
    rejected_real = sum(truth.find(r["a"]["id"]) == truth.find(r["b"]["id"]) for r in rejected)

    print(f"Accounts scanned: {len(accounts)}  |  planted duplicates: {total}\n")
    print("TIER 1  Auto-merge (same domain)")
    print(f"  pairs merged:   {len(auto_pairs)}")
    print(f"  precision:      {auto_correct / len(auto_pairs):.0%}" if auto_pairs else "  precision: n/a")
    print(f"  dupes caught:   {caught_auto} of {total}\n")
    print("TIER 2  Human review (same name, different or missing domain)")
    for risk in ("domain_missing", "domain_conflict"):
        real, n = by_risk[risk]
        if n:
            print(f"  {risk:<16} {n:>3} items, {real} real dupes ({real / n:.0%})")
    print(f"  dupes caught:   {caught_review} of {total}")
    print(f"  rejected (failed corroboration): {len(rejected)}, real dupes wrongly rejected: {rejected_real}\n")
    print(f"TOTAL recall:     {(caught_auto + caught_review) / total:.0%}")
    print(f"Review workload:  {len(items)} items  ->  output/review_queue.csv")
