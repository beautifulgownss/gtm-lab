# 001: Sandbox database

**Status:** Accepted
**Date:** 2026-12-07

## Context
All 19 builds need shared CRM and product data to read and write. Separate fake data per build would mean 19 disconnected demos instead of one GTM stack.

## Options
| Option | Pros | Cons |
|---|---|---|
| Postgres (local, Homebrew) | Real SQL, free, JSONB for events, same engine as most warehouses and Supabase | Local only |
| SQLite | Zero setup | Weak types, no arrays, not what GTM teams run |
| Real CRM sandbox (HubSpot/Salesforce dev) | Real APIs | Rate limits, can't plant controlled mess, slow to reset |

## Decision
Local Postgres 16 with five tables: accounts, contacts, opportunities, workspaces, product_events. Seeded by a deterministic script (seed 42) that plants known problems and writes an answer key.

## Tradeoffs
- `contacts.account_id` is nullable on purpose so orphan contacts can exist.
- `workspaces.signup_domain` is separate from `accounts.domain` because linking product users to CRM accounts is the PQL problem.
- Fake data means fake patterns. The hidden ICP is planted, so Build 3 results prove the method, not a market insight.

## What I'd revisit
Swap in a HubSpot developer sandbox for the API integration builds (Reverse ETL, Inbound Router).
