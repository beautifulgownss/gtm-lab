"""Step 1 of CRM Hygiene: find duplicate accounts with exact matching on normalized keys.

Two accounts are linked if they share a normalized domain OR a normalized name.
Linked accounts form clusters (union-find), so A~B and B~C puts A, B, C together.
The oldest record in each cluster is the survivor.

Run from the repo root:  python builds/01-crm-hygiene/dedupe_accounts.py
"""
import json
import os
from collections import defaultdict

import psycopg
from dotenv import load_dotenv

from normalize import normalize_company_name, normalize_domain

load_dotenv()
HERE = os.path.dirname(__file__)
ANSWER_KEY = os.path.join(HERE, "..", "..", "sandbox", "answer_key.json")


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
        rows = conn.execute("SELECT id::text, name, domain, created_at FROM accounts").fetchall()
    return [{"id": r[0], "name": r[1], "domain": r[2], "created_at": r[3]} for r in rows]


def find_clusters(accounts):
    uf = UnionFind()
    reasons = defaultdict(set)  # cluster member -> which keys matched
    for key_name, fn, field in [("domain", normalize_domain, "domain"),
                                ("name", normalize_company_name, "name")]:
        buckets = defaultdict(list)
        for a in accounts:
            k = fn(a[field])
            if k:
                buckets[k].append(a["id"])
        for ids in buckets.values():
            if len(ids) > 1:
                for other in ids[1:]:
                    uf.union(ids[0], other)
                for i in ids:
                    reasons[i].add(key_name)

    clusters = defaultdict(list)
    for a in accounts:
        clusters[uf.find(a["id"])].append(a)
    return [c for c in clusters.values() if len(c) > 1], reasons


def to_pairs(clusters):
    """Survivor = oldest record. Every other member is a duplicate of it."""
    pairs = []
    for c in clusters:
        c = sorted(c, key=lambda a: a["created_at"])
        survivor = c[0]
        pairs += [(survivor["id"], dup["id"]) for dup in c[1:]]
    return pairs


def evaluate(pairs, clusters):
    """Score against the answer key.
    Recall: a planted dupe counts as caught if both records land in the same cluster.
    Precision: a flagged pair counts as real if the answer key links the two records.
    """
    with open(ANSWER_KEY) as f:
        key = json.load(f)
    truth = UnionFind()
    for p in key["duplicate_accounts"]:
        truth.union(p["original_id"], p["duplicate_id"])
    cluster_of = {a["id"]: i for i, c in enumerate(clusters) for a in c}

    misses = [p for p in key["duplicate_accounts"]
              if cluster_of.get(p["original_id"]) is None
              or cluster_of.get(p["original_id"]) != cluster_of.get(p["duplicate_id"])]
    false_pos = [p for p in pairs if truth.find(p[0]) != truth.find(p[1])]
    recall = 1 - len(misses) / len(key["duplicate_accounts"])
    precision = 1 - len(false_pos) / len(pairs) if pairs else 0
    return precision, recall, misses, false_pos


if __name__ == "__main__":
    accounts = load_accounts()
    clusters, reasons = find_clusters(accounts)
    pairs = to_pairs(clusters)
    precision, recall, misses, false_pos = evaluate(pairs, clusters)
    by_id = {a["id"]: a for a in accounts}

    print(f"Accounts scanned:   {len(accounts)}")
    print(f"Duplicate pairs:    {len(pairs)}")
    print(f"Precision:          {precision:.0%}  (of pairs flagged, how many were real)")
    print(f"Recall:             {recall:.0%}  (of planted dupes, how many were caught)")

    if misses:
        print(f"\nMissed ({len(misses)}):")
        for m in misses:
            o, d = by_id[m["original_id"]], by_id[m["duplicate_id"]]
            print(f"  {o['name']!r} / {o['domain']!r}  vs  {d['name']!r} / {d['domain']!r}  [{m['name_mess']}, {m['domain_mess']}]")
    if false_pos:
        print(f"\nFalse positives ({len(false_pos)}):")
        for fp in list(false_pos)[:10]:
            a, b = (by_id[i] for i in fp)
            print(f"  {a['name']!r} / {a['domain']!r}  vs  {b['name']!r} / {b['domain']!r}")
