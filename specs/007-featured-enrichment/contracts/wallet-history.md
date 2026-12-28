# Contract: Two Wallet-History Stories

**Feature**: `007-featured-enrichment`  
**Owns**: FR-012, FR-014

## Story A — Lifetime hydrate (featured)

On first featured sight of a `proxy_wallet` without a current wallets version:

- Budgeted Data API walk (`/v2/user-stats`, capped trades/activity with `taker_only=false` and `end` at `trade_ts`, resolved positions as of `trade_ts`). Resolved positions are exited `CLOSED` rows plus still-held `REDEEMABLE` / `REDEEMABLE_LOST` rows. User-stats is stored on the payload and is not fill-time lifetime profit. Current stored rows still use the closed-only producer until G-077 repair.
- Persist pre-`trade_ts` facts; cache a `wallets` version.
- Cap pages/time → `wallet_hydrate_status=partial`; budget skip → `skipped_budget` / `pending`; failure → `failed`.
- `lifetime_is_first_trade` is `true` only on a **complete empty** walk; else `null`.
- The covering row for a fill is the closest covering `hit`, else the closest covering row, then the latest write. Rows the hydrate arm cannot reuse rank last.
- Later fills reuse a covering truncated partial.
- At most one `hydrate_upgrade` per wallet and budget version, queued only when the full walk is estimated to fit the heavy page cap. The estimate uses `all_time_pnl.trade_count`, 1,000 trades per page, and the resolved-position pages needed for `CLOSED`, `REDEEMABLE`, and `REDEEMABLE_LOST`. Current stored estimates still count closed positions only until G-077 repair.
- The upgrade resumes from where the first walk stopped. A failed upgrade keeps the earlier partial.
- A successful upgrade queues a `retry` refresh for later partial fills of that wallet with a fully-enriched snapshot at the current pin.

## Story B — Archive-path wallet features

Derived from the local admitted `trades` tape (and later fills) for that `proxy_wallet`. Not interchangeable with hydrate.

## Stratification (required)

Any analysis combining hydrate and archive-path wallet features MUST stratify by `wallet_hydrate_status` (and funding exactness flags when used). Silent lifetime↔archive hybrids are rejected.

## Funding dimension

`proxy_funding` writers: scheduled Dune sync + Transfer-log miss/top-up. Snapshot fields rematerialize with `known_at` ≤ `trade_ts`; event-sourced edges by event time before `trade_ts`. No per-fill Dune calls.

- Transfer-log scans end at the fill's block and read every collateral token in one request.
- A row with deposits covers a fill only when its deposits are proven at or before the fill. An empty complete scan covers fills at or after its `scan_horizon_at` while its lookback overlaps.
- A covering `hit` outranks a later partial or empty scan.
- `transfer_logs_v4` scans USDC.e, native USDC, and pUSD. Inflows under $1 are ignored.
- Protocol inflows are Polymarket payouts, rewards, rebates, Perps withdrawals, pUSD mints not made by the onramp, trade settlements, transactions that involve an exchange or position tokens, and senders paying 20 or more recipients in one transaction.
- A pUSD mint through the onramp names the address that supplied the USDC as the funder.
- `funding_route` is `router_or_deposit` for onramp deposits, for senders that wrapped pUSD in the same transaction, and for known deposit services. Other deposits are `direct`.
- `router_or_deposit` funding is excluded from funder clusters. `first_funding_exact` is unchanged.
- A stored creation time is mapped to a block at or before that time using measured block time.
