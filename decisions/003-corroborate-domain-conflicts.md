# 003: Domain-conflict review items need corroboration

**Status:** Accepted
**Date:** 2026-12-07
**Build:** 01 CRM Hygiene

## Context
After decision 002, the review queue had 56 items. 52 were `domain_conflict` (same name, different domains) and none were real duplicates. A reviewer would spend 93% of their time on noise.

## Options
| Option | Rule | Risk |
|---|---|---|
| A | Drop domain_conflict items | Misses real dupes with two domains (rebrands, acme.com vs acme.io) |
| B | Keep them, sort to the bottom | Queue stays bloated; reviewers stop trusting it |
| C | Queue only if firmographics agree | Rule could reject a real dupe if the data is stale |

## Decision
C. Check three signals: same state, same industry, employee count within 25%. Queue if at least 2 of 3 agree. Rejected items are logged, not deleted.

## Result
| | Before | After |
|---|---|---|
| Review queue | 56 | 5 |
| Real dupes in queue | 4 | 4 |
| Real dupes wrongly rejected | n/a | 0 |
| Total recall | 100% | 100% |

91% less review work with no loss in recall.

## Blind spot (tested)
The first seed planted no real duplicates with two different domains, so the rule was untested on the case it exists for. Added 5 rebrand dupes to the seed (acme.com to acme.io, .ai, .co, .app) with matching firmographics.

| | Result |
|---|---|
| Rebrands queued for review | 5 of 5 |
| Signals matched | all 3 on every rebrand |
| Review queue | 10 items, 9 real (90%) |
| Total recall | 100% |

Idea for later: a shared domain stem with a different TLD (reed.com vs reed.ai) is itself a strong signal and could rank those items first.
