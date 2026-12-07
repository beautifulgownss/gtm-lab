# 002: Account dedupe uses auto-merge plus a human review queue

**Status:** Accepted
**Date:** 2026-12-07
**Build:** 01 CRM Hygiene

## Context
First pass matched accounts on normalized domain OR normalized name. Recall was 100% but precision was 60%: 26 bad pairs, all from names that collapse after stripping suffixes ("Davis PLC" and "Davis and Sons" both become "davis") even though their domains differ.

## Options
| Option | Rule | Risk |
|---|---|---|
| A | Name match only when a domain is missing | Silent wrong merges if the rule is off |
| B | Require name AND domain | Misses every dupe with no domain |
| C | Domain match auto-merges, name match goes to human review | Review workload |

## Decision
C. A wrong merge in a CRM is expensive and hard to undo (owners, activity history, opportunities get combined). A review queue keeps humans on the ambiguous calls.

## Result
| Tier | Items | Real dupes |
|---|---|---|
| Auto-merge (domain) | 36 | 36 (100%) |
| Review: domain_missing | 4 | 4 (100%) |
| Review: domain_conflict | 52 | 0 (0%) |

Total recall 100%, zero wrong auto-merges.

## What I learned
The `domain_conflict` bucket is 52 reviews with no real dupes. Labeling items by risk let the data show which bucket is noise. Next: decide whether to drop or deprioritize conflict items, and test whether fuzzy matching adds anything.
