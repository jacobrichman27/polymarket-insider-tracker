# 012 funding-token organic soak — start

| Item | Value |
| --- | --- |
| Mark | `2026-12-18T21:59:56Z` |
| Wall end | `2026-12-18T22:29:56Z` (1800s) |
| Tracker PID | 76247 |
| Stopper PID | 76250 |
| Health | `:8089` |
| Env | `.env.featuring-audit` dry-run |
| Tree | `b91465e` (012 merged on fork main) |
| Feature version | `b.v20` |
| Preflight | Abandoned **132** leftover pending work items |

## Baseline (latest `proxy_funding` per wallet)

| Metric | n |
| --- | ---: |
| hits | 29 |
| labeled (`USDC.e` / `native USDC` / `pUSD`) | 2 |
| hit + funder, missing token | 27 |

(The 2 labeled rows are from T018 forced refresh; missing-token hits are expected without mass backfill.)

## Why this soak

Corroborate that **organic** enrichment (no hand-forced truncated rescan) writes `first_funding_token` on fresh transfer_logs funding hits, and Useful stays free of `ok`+null.

## Watch

1. New `proxy_funding` rows with `known_at >= mark` and `first_funding_token ∈ {USDC.e, native USDC}`
2. Useful FE cohort: **0** `ok`+null for `first_funding_token`
3. Never emit `pUSD` in this soak
4. No burn-in

## Logs

- Tracker: `/tmp/012_token_soak_tracker.log`
- Stopper: `/tmp/012_token_soak_stopper.log`
- Mark: `/tmp/012_token_soak_mark.txt`
