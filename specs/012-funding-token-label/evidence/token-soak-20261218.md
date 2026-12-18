# 012 funding-token organic soak — result

| Item | Value |
| --- | --- |
| Mark | `2026-12-18T21:59:56Z` |
| Wall end | `2026-12-18T22:29:56Z` (1800s) |
| Tree | `b91465e` |
| Env | `.env.featuring-audit` dry-run |
| Feature version | `b.v20` |
| Verdict | **PASS** |

Start: [`token-soak-start-20261218.md`](./token-soak-start-20261218.md)  
Machine: [`token-soak-20261218.json`](./token-soak-20261218.json)

## Final census

| Metric | n |
| --- | ---: |
| `proxy_funding` rows since mark | 27 |
| Hits since mark | 1 |
| Labeled since mark (`USDC.e` / `native USDC`) | **1** |
| `pUSD` since mark | **0** |
| Latest labeled (all wallets) | 3 (was 2 at start) |
| FE `fully_enriched` rows | 1782 |
| Useful `ok`+null | **0** |
| Useful `ok`+label | 3 |
| Work completed since mark | 86 (insert_time 35) |

## Organic label sample

- Wallet `0x60a92c86…5a71` — funding hit at `2026-12-18T22:06:24Z` with `first_funding_token=USDC.e` (amount 7500) without hand-forced truncated rescan.

## Pass gates

- Organic labeled hit ≥ 1
- Cohort Useful `ok`+null = 0
- No `pUSD` emit

## Notes

- Pre-existing hit dims without token remain unlabeled (no mass backfill) — still **27** hit+funder missing token on latest-per-wallet.
- Reuse of completed unlabeled hits is expected; new Transfer walks pick up the label.
